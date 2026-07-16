import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Approval, DataRequest, User
from app.models.enums import RequestStatus, Role
from app.schemas.auth import AuthUser
from app.schemas.workflow import (
    ApprovalRouteStep,
    ApprovalView,
    RiskAssessment,
    RiskReason,
    WorkflowTransitionResponse,
)
from app.services.audit import find_idempotent_event, record_audit
from app.services.notifications import DatabaseNotificationProvider
from app.services.risk import assess_risk


class WorkflowNotFoundError(Exception):
    pass


class WorkflowConflictError(Exception):
    pass


class WorkflowValidationError(Exception):
    pass


@dataclass(frozen=True)
class ActionContext:
    correlation_id: str
    idempotency_key: str | None = None
    source_ip: str | None = None
    user_agent: str | None = None


def preview_risk(
    database: Session, request_id: uuid.UUID, user: AuthUser
) -> RiskAssessment:
    record = _request(database, request_id)
    if record.requester_id != user.id and "requests:read_all" not in user.permissions:
        raise WorkflowNotFoundError
    return assess_risk(database, record)


def submit_for_review(
    database: Session,
    request_id: uuid.UUID,
    version: int,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    duplicate = _duplicate(database, user, "REQUEST_SUBMITTED", context)
    if duplicate:
        return duplicate
    record = _request(database, request_id)
    if record.requester_id != user.id:
        raise WorkflowNotFoundError
    if record.status != RequestStatus.DRAFT or record.version != version:
        raise WorkflowConflictError("Only the current draft version can be submitted")
    missing = submission_errors(record)
    if missing:
        raise WorkflowValidationError(", ".join(missing))

    risk = assess_risk(database, record)
    _store_risk(record, risk)
    now = datetime.now(UTC)
    record.status = RequestStatus.SUBMITTED
    record.submitted_at = now
    record.current_step = "submitted"
    record.version += 1
    record_audit(
        database,
        request_id=record.id,
        actor_id=user.id,
        action="REQUEST_SUBMITTED",
        entity_type="DataRequest",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": RequestStatus.DRAFT.value, "version": version},
        new={
            "status": RequestStatus.SUBMITTED.value,
            "version": record.version,
            "risk_level": risk.level,
            "risk_score": risk.score,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    approvals = _create_approval_round(database, record, risk, round_number=1, now=now)
    record.status = RequestStatus.UNDER_REVIEW
    record.current_step = "review"
    record_audit(
        database,
        request_id=record.id,
        actor_id=user.id,
        action="REVIEW_STARTED",
        entity_type="DataRequest",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": RequestStatus.SUBMITTED.value},
        new={"status": RequestStatus.UNDER_REVIEW.value, "approval_count": len(approvals)},
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    notifications = DatabaseNotificationProvider(database)
    notifications.send_in_app(
        record.requester_id,
        record.id,
        "REQUEST_SUBMITTED",
        "Request submitted",
        f"{record.request_number} entered governance review.",
    )
    _notify_assignee(notifications, approvals[0], record)
    database.commit()
    return _transition(record, "Request submitted for review")


def resubmit_for_review(
    database: Session,
    request_id: uuid.UUID,
    version: int,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    duplicate = _duplicate(database, user, "REQUEST_RESUBMITTED", context)
    if duplicate:
        return duplicate
    record = _request(database, request_id)
    if record.requester_id != user.id:
        raise WorkflowNotFoundError
    if record.status != RequestStatus.NEED_MORE_INFORMATION or record.version != version:
        raise WorkflowConflictError(
            "Only the current information-requested version can be resubmitted"
        )
    missing = submission_errors(record)
    if missing:
        raise WorkflowValidationError(", ".join(missing))

    risk = assess_risk(database, record)
    _store_risk(record, risk)
    next_round = int(
        database.scalar(
            select(func.max(Approval.round)).where(Approval.request_id == record.id)
        )
        or 0
    ) + 1
    record.status = RequestStatus.RESUBMITTED
    record.current_step = "resubmitted"
    record.version += 1
    record_audit(
        database,
        request_id=record.id,
        actor_id=user.id,
        action="REQUEST_RESUBMITTED",
        entity_type="DataRequest",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": RequestStatus.NEED_MORE_INFORMATION.value, "version": version},
        new={"status": RequestStatus.RESUBMITTED.value, "version": record.version},
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    approvals = _create_approval_round(
        database, record, risk, round_number=next_round, now=datetime.now(UTC)
    )
    record.status = RequestStatus.UNDER_REVIEW
    record.current_step = "review"
    record_audit(
        database,
        request_id=record.id,
        actor_id=user.id,
        action="REVIEW_RESTARTED",
        entity_type="DataRequest",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": RequestStatus.RESUBMITTED.value},
        new={"status": RequestStatus.UNDER_REVIEW.value, "round": next_round},
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    notifications = DatabaseNotificationProvider(database)
    notifications.send_in_app(
        record.requester_id,
        record.id,
        "REQUEST_RESUBMITTED",
        "Request resubmitted",
        f"{record.request_number} re-entered governance review.",
    )
    _notify_assignee(notifications, approvals[0], record)
    database.commit()
    return _transition(record, "Request resubmitted for review")


def cancel_workflow_request(
    database: Session,
    request_id: uuid.UUID,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    duplicate = _duplicate(database, user, "REQUEST_CANCELLED", context)
    if duplicate:
        return duplicate
    record = _request(database, request_id)
    if record.requester_id != user.id:
        raise WorkflowNotFoundError
    allowed = {
        RequestStatus.DRAFT,
        RequestStatus.SUBMITTED,
        RequestStatus.UNDER_REVIEW,
        RequestStatus.NEED_MORE_INFORMATION,
    }
    if record.status not in allowed:
        raise WorkflowConflictError("This request can no longer be cancelled")
    previous = record.status
    record.status = RequestStatus.CANCELLED
    record.current_step = "cancelled"
    record.version += 1
    for approval in record.approvals:
        if approval.status in {"PENDING", "WAITING"}:
            approval.status = "CANCELLED"
    record_audit(
        database,
        request_id=record.id,
        actor_id=user.id,
        action="REQUEST_CANCELLED",
        entity_type="DataRequest",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": previous.value},
        new={"status": record.status.value, "version": record.version},
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    database.commit()
    return _transition(record, "Request cancelled")


def submission_errors(record: DataRequest) -> list[str]:
    missing: list[str] = []
    required_text = {
        "title": record.title,
        "business_purpose": record.business_purpose,
        "department": record.department,
        "usage_type": record.usage_type,
        "access_type": record.access_type,
        "data_protection_measures": record.data_protection_measures,
    }
    missing.extend(name for name, value in required_text.items() if not value or not value.strip())
    if not record.assets:
        missing.append("assets")
    if record.requested_start_date is None or record.requested_end_date is None:
        missing.append("requested_dates")
    if record.retention_period_days is None:
        missing.append("retention_period_days")
    if record.external_sharing and not record.external_recipients:
        missing.append("external_recipients")
    required_declarations = {
        "purpose_only",
        "no_forwarding",
        "protect_personal_data",
        "delete_on_expiry",
        "report_issues",
    }
    if not all(record.declarations_json.get(key) for key in required_declarations):
        missing.append("declarations")
    return missing


def approval_view(approval: Approval) -> ApprovalView:
    return ApprovalView(
        id=approval.id,
        approver_id=approval.approver_id,
        approver_name=approval.approver.display_name,
        approval_type=approval.approval_type,
        round=approval.round,
        sequence=approval.sequence,
        status=approval.status,
        decision=approval.decision,
        comments=approval.comments,
        conditions=approval.conditions_json,
        decided_at=approval.decided_at,
        due_at=approval.due_at,
    )


def stored_risk(record: DataRequest) -> RiskAssessment | None:
    if not record.risk_level or record.risk_score is None:
        return None
    return RiskAssessment(
        score=record.risk_score,
        level=record.risk_level,  # type: ignore[arg-type]
        reasons=[RiskReason.model_validate(reason) for reason in record.risk_reasons_json],
        approval_route=[
            ApprovalRouteStep.model_validate(step) for step in record.approval_route_json
        ],
        estimated_review_hours=record.estimated_review_hours or 0,
        policy_version_id=record.policy_version_id,
        policy_version_number=record.policy_version_number,
    )


def _store_risk(record: DataRequest, risk: RiskAssessment) -> None:
    record.risk_level = risk.level
    record.risk_score = risk.score
    record.risk_reasons_json = [reason.model_dump() for reason in risk.reasons]
    record.approval_route_json = [step.model_dump() for step in risk.approval_route]
    record.estimated_review_hours = risk.estimated_review_hours
    record.policy_version_id = risk.policy_version_id
    record.policy_version_number = risk.policy_version_number


def _create_approval_round(
    database: Session,
    record: DataRequest,
    risk: RiskAssessment,
    round_number: int,
    now: datetime,
) -> list[Approval]:
    approvals = []
    for step in risk.approval_route:
        approver = _reviewer(database, step.approval_type)
        if approver is None:
            raise WorkflowValidationError(
                f"No active {step.approval_type} reviewer is configured"
            )
        approval = Approval(
            request_id=record.id,
            approver_id=approver.id,
            approver=approver,
            approval_type=step.approval_type,
            round=round_number,
            sequence=step.sequence,
            status="PENDING" if step.sequence == 1 else "WAITING",
            due_at=now + timedelta(hours=risk.estimated_review_hours),
        )
        database.add(approval)
        approvals.append(approval)
    database.flush()
    return approvals


def _reviewer(database: Session, approval_type: str) -> User | None:
    try:
        role = Role(approval_type)
    except ValueError:
        return None
    preferred_email = {
        "DATA_OWNER": "owner@autogov.local",
        "DATA_STEWARD": "steward@autogov.local",
        "SECURITY_REVIEWER": "security@autogov.local",
    }.get(approval_type)
    query = select(User).where(User.active.is_(True), User.role == role)
    if preferred_email:
        preferred = database.scalar(query.where(User.email == preferred_email))
        if preferred is not None:
            return preferred
    return database.scalar(query.order_by(User.created_at, User.id))


def _request(database: Session, request_id: uuid.UUID) -> DataRequest:
    record = database.scalar(
        select(DataRequest)
        .options(
            selectinload(DataRequest.assets),
            selectinload(DataRequest.requester),
            selectinload(DataRequest.approvals).selectinload(Approval.approver),
        )
        .where(DataRequest.id == request_id)
    )
    if record is None:
        raise WorkflowNotFoundError
    return record


def _duplicate(
    database: Session, user: AuthUser, action: str, context: ActionContext
) -> WorkflowTransitionResponse | None:
    event = find_idempotent_event(database, user.id, action, context.idempotency_key)
    if event is None or event.request_id is None:
        return None
    record = _request(database, event.request_id)
    return _transition(record, "Action already processed")


def _transition(record: DataRequest, message: str) -> WorkflowTransitionResponse:
    return WorkflowTransitionResponse(
        request_id=record.id,
        request_number=record.request_number,
        status=record.status,
        version=record.version,
        message=message,
    )


def _notify_assignee(
    notifications: DatabaseNotificationProvider, approval: Approval, record: DataRequest
) -> None:
    notifications.send_in_app(
        approval.approver_id,
        record.id,
        "APPROVAL_ASSIGNED",
        "Approval assigned",
        f"{record.request_number} is waiting for your review.",
    )
