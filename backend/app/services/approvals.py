import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Approval, DataRequest, RequestedAsset, User
from app.models.enums import RequestStatus, Role
from app.schemas.approvals import (
    ApprovalDetail,
    ApprovalListResponse,
    ApprovalRequestSummary,
    ApprovalSummary,
)
from app.schemas.auth import AuthUser
from app.schemas.requests import RequestedAssetView
from app.schemas.workflow import (
    ReassignApprovalRequest,
    WorkflowActionRequest,
    WorkflowTransitionResponse,
)
from app.services.audit import find_idempotent_event, record_audit
from app.services.notifications import DatabaseNotificationProvider
from app.services.provisioning import create_for_approved_request
from app.services.workflow import ActionContext, approval_view, stored_risk


class ApprovalNotFoundError(Exception):
    pass


class ApprovalConflictError(Exception):
    pass


class ApprovalValidationError(Exception):
    pass


REVIEW_ROLES = {Role.DATA_OWNER, Role.DATA_STEWARD, Role.SECURITY_REVIEWER, Role.ADMIN}


def list_approvals(
    database: Session,
    user: AuthUser,
    approval_status: str | None,
    page: int,
    page_size: int,
) -> ApprovalListResponse:
    filters = []
    if user.role != Role.ADMIN:
        filters.append(Approval.approver_id == user.id)
    if approval_status:
        filters.append(Approval.status == approval_status)
    total = int(
        database.scalar(select(func.count()).select_from(Approval).where(*filters)) or 0
    )
    records = list(
        database.scalars(
            select(Approval)
            .options(
                selectinload(Approval.approver),
                selectinload(Approval.request).selectinload(DataRequest.requester),
            )
            .where(*filters)
            .order_by(Approval.due_at, Approval.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return ApprovalListResponse(
        items=[
            ApprovalSummary(
                id=record.id,
                request_id=record.request.id,
                request_number=record.request.request_number,
                request_title=record.request.title,
                requester_name=record.request.requester.display_name,
                department=record.request.department,
                approval_type=record.approval_type,
                sequence=record.sequence,
                status=record.status,
                request_status=record.request.status,
                risk_level=record.request.risk_level,
                risk_score=record.request.risk_score,
                due_at=record.due_at,
                created_at=record.created_at,
            )
            for record in records
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def approval_detail(
    database: Session, approval_id: uuid.UUID, user: AuthUser
) -> ApprovalDetail:
    record = _approval(database, approval_id)
    if record.approver_id != user.id and user.role != Role.ADMIN:
        raise ApprovalNotFoundError
    request_record = record.request
    can_decide = (
        record.status == "PENDING"
        and request_record.status == RequestStatus.UNDER_REVIEW
        and (record.approver_id == user.id or user.role == Role.ADMIN)
    )
    return ApprovalDetail(
        approval=approval_view(record),
        request=ApprovalRequestSummary(
            id=request_record.id,
            request_number=request_record.request_number,
            title=request_record.title,
            requester_name=request_record.requester.display_name,
            department=request_record.department,
            business_purpose=request_record.business_purpose,
            expected_outcome=request_record.expected_outcome,
            requested_start_date=(
                request_record.requested_start_date.isoformat()
                if request_record.requested_start_date
                else None
            ),
            requested_end_date=(
                request_record.requested_end_date.isoformat()
                if request_record.requested_end_date
                else None
            ),
            retention_period_days=request_record.retention_period_days,
            contains_personal_data=request_record.contains_personal_data,
            external_sharing=request_record.external_sharing,
            estimated_volume=request_record.estimated_volume,
            status=request_record.status,
            version=request_record.version,
            assets=[_asset_view(asset) for asset in request_record.assets],
        ),
        risk=stored_risk(request_record),
        prior_approvals=[
            approval_view(item)
            for item in sorted(
                request_record.approvals, key=lambda item: (item.round, item.sequence)
            )
        ],
        can_decide=can_decide,
        can_reassign=can_decide,
    )


def approve(
    database: Session,
    approval_id: uuid.UUID,
    payload: WorkflowActionRequest,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    action = "APPROVAL_APPROVED"
    duplicate = _duplicate(database, user, action, context)
    if duplicate:
        return duplicate
    record = _pending_approval(database, approval_id, payload.version, user)
    if payload.conditions and not payload.comments:
        raise ApprovalValidationError("Comments are required when approval conditions are set")
    now = datetime.now(UTC)
    record.status = "DECIDED"
    record.decision = "APPROVED_WITH_CONDITIONS" if payload.conditions else "APPROVED"
    record.comments = payload.comments
    record.conditions_json = payload.conditions
    record.decided_at = now
    request_record = record.request
    request_record.version += 1
    next_approval = database.scalar(
        select(Approval)
        .where(
            Approval.request_id == request_record.id,
            Approval.round == record.round,
            Approval.sequence > record.sequence,
            Approval.status == "WAITING",
        )
        .order_by(Approval.sequence)
    )
    notifications = DatabaseNotificationProvider(database)
    if next_approval:
        next_approval.status = "PENDING"
        message = "Approval recorded; the next review step is active"
        notifications.send_in_app(
            next_approval.approver_id,
            request_record.id,
            "APPROVAL_ASSIGNED",
            "Approval assigned",
            f"{request_record.request_number} is waiting for your review.",
        )
    else:
        request_record.status = RequestStatus.APPROVED
        request_record.current_step = "approved"
        request_record.approved_at = now
        create_for_approved_request(database, request_record)
        message = "Request approved"
        notifications.send_in_app(
            request_record.requester_id,
            request_record.id,
            "REQUEST_APPROVED",
            "Request approved",
            f"{request_record.request_number} completed governance review.",
        )
    record_audit(
        database,
        request_id=request_record.id,
        actor_id=user.id,
        action=action,
        entity_type="Approval",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"status": "PENDING", "request_status": RequestStatus.UNDER_REVIEW.value},
        new={
            "decision": record.decision,
            "comments": payload.comments,
            "conditions": payload.conditions,
            "request_status": request_record.status.value,
            "version": request_record.version,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    database.commit()
    return _transition(request_record, record.id, message)


def reject(
    database: Session,
    approval_id: uuid.UUID,
    payload: WorkflowActionRequest,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    if not payload.comments or not payload.comments.strip():
        raise ApprovalValidationError("Comments are required when rejecting a request")
    record = _pending_approval(database, approval_id, payload.version, user)
    duplicate = _duplicate(database, user, "APPROVAL_REJECTED", context)
    if duplicate:
        return duplicate
    request_record = record.request
    _finish_decision(record, "REJECTED", payload.comments, payload.conditions)
    _cancel_waiting(request_record, record.round)
    request_record.status = RequestStatus.REJECTED
    request_record.current_step = "rejected"
    request_record.version += 1
    _decision_audit(
        database, record, user, context, "APPROVAL_REJECTED", request_record, payload
    )
    DatabaseNotificationProvider(database).send_in_app(
        request_record.requester_id,
        request_record.id,
        "REQUEST_REJECTED",
        "Request rejected",
        f"{request_record.request_number} was not approved.",
    )
    database.commit()
    return _transition(request_record, record.id, "Request rejected")


def request_information(
    database: Session,
    approval_id: uuid.UUID,
    payload: WorkflowActionRequest,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    if not payload.comments or not payload.comments.strip():
        raise ApprovalValidationError("Comments are required when requesting information")
    duplicate = _duplicate(database, user, "APPROVAL_INFORMATION_REQUESTED", context)
    if duplicate:
        return duplicate
    record = _pending_approval(database, approval_id, payload.version, user)
    request_record = record.request
    record.status = "INFORMATION_REQUESTED"
    record.decision = "NEED_MORE_INFORMATION"
    record.comments = payload.comments
    record.decided_at = datetime.now(UTC)
    request_record.status = RequestStatus.NEED_MORE_INFORMATION
    request_record.current_step = "information_requested"
    request_record.version += 1
    _decision_audit(
        database,
        record,
        user,
        context,
        "APPROVAL_INFORMATION_REQUESTED",
        request_record,
        payload,
    )
    DatabaseNotificationProvider(database).send_in_app(
        request_record.requester_id,
        request_record.id,
        "MORE_INFORMATION_REQUESTED",
        "More information required",
        f"{request_record.request_number} requires an update before review can continue.",
    )
    database.commit()
    return _transition(request_record, record.id, "More information requested")


def reassign(
    database: Session,
    approval_id: uuid.UUID,
    payload: ReassignApprovalRequest,
    user: AuthUser,
    context: ActionContext,
) -> WorkflowTransitionResponse:
    duplicate = _duplicate(database, user, "APPROVAL_REASSIGNED", context)
    if duplicate:
        return duplicate
    record = _pending_approval(database, approval_id, payload.version, user)
    target = database.scalar(
        select(User).where(User.id == payload.approver_id, User.active.is_(True))
    )
    if target is None or target.role not in REVIEW_ROLES:
        raise ApprovalValidationError("The selected user cannot review requests")
    previous_approver = record.approver_id
    record.approver_id = target.id
    record.approver = target
    record.request.version += 1
    record_audit(
        database,
        request_id=record.request_id,
        actor_id=user.id,
        action="APPROVAL_REASSIGNED",
        entity_type="Approval",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"approver_id": str(previous_approver)},
        new={
            "approver_id": str(target.id),
            "comments": payload.comments,
            "version": record.request.version,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    DatabaseNotificationProvider(database).send_in_app(
        target.id,
        record.request_id,
        "APPROVAL_ASSIGNED",
        "Approval reassigned",
        f"{record.request.request_number} is waiting for your review.",
    )
    database.commit()
    return _transition(record.request, record.id, "Approval reassigned")


def _pending_approval(
    database: Session, approval_id: uuid.UUID, version: int, user: AuthUser
) -> Approval:
    record = _approval(database, approval_id)
    if record.approver_id != user.id and user.role != Role.ADMIN:
        raise ApprovalNotFoundError
    if record.status != "PENDING" or record.request.status != RequestStatus.UNDER_REVIEW:
        raise ApprovalConflictError("This approval is not active")
    if record.request.version != version:
        raise ApprovalConflictError("The request was changed in another session")
    return record


def _approval(database: Session, approval_id: uuid.UUID) -> Approval:
    record = database.scalar(
        select(Approval)
        .options(
            selectinload(Approval.approver),
            selectinload(Approval.request).selectinload(DataRequest.requester),
            selectinload(Approval.request).selectinload(DataRequest.assets),
            selectinload(Approval.request)
            .selectinload(DataRequest.approvals)
            .selectinload(Approval.approver),
        )
        .where(Approval.id == approval_id)
    )
    if record is None:
        raise ApprovalNotFoundError
    return record


def _finish_decision(
    record: Approval, decision: str, comments: str, conditions: dict[str, object]
) -> None:
    record.status = "DECIDED"
    record.decision = decision
    record.comments = comments
    record.conditions_json = conditions
    record.decided_at = datetime.now(UTC)


def _cancel_waiting(request_record: DataRequest, round_number: int) -> None:
    for approval in request_record.approvals:
        if approval.round == round_number and approval.status == "WAITING":
            approval.status = "CANCELLED"


def _decision_audit(
    database: Session,
    approval: Approval,
    user: AuthUser,
    context: ActionContext,
    action: str,
    request_record: DataRequest,
    payload: WorkflowActionRequest,
) -> None:
    record_audit(
        database,
        request_id=request_record.id,
        actor_id=user.id,
        action=action,
        entity_type="Approval",
        entity_id=str(approval.id),
        correlation_id=context.correlation_id,
        previous={"status": "PENDING", "request_status": RequestStatus.UNDER_REVIEW.value},
        new={
            "decision": approval.decision,
            "comments": payload.comments,
            "conditions": payload.conditions,
            "request_status": request_record.status.value,
            "version": request_record.version,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )


def _duplicate(
    database: Session, user: AuthUser, action: str, context: ActionContext
) -> WorkflowTransitionResponse | None:
    event = find_idempotent_event(database, user.id, action, context.idempotency_key)
    if event is None or event.request_id is None:
        return None
    request_record = database.get(DataRequest, event.request_id)
    if request_record is None:
        return None
    approval_id = uuid.UUID(event.entity_id) if event.entity_type == "Approval" else None
    return _transition(request_record, approval_id, "Action already processed")


def _transition(
    request_record: DataRequest, approval_id: uuid.UUID | None, message: str
) -> WorkflowTransitionResponse:
    return WorkflowTransitionResponse(
        request_id=request_record.id,
        request_number=request_record.request_number,
        status=request_record.status,
        version=request_record.version,
        approval_id=approval_id,
        message=message,
    )


def _asset_view(asset: RequestedAsset) -> RequestedAssetView:
    owners = asset.owner_snapshot_json.get("items", [])
    domains = asset.domain_snapshot_json.get("items", [])
    return RequestedAssetView(
        id=asset.id,
        entity_id=asset.openmetadata_entity_id,
        entity_type=asset.entity_type,
        fully_qualified_name=asset.fully_qualified_name,
        display_name=asset.display_name,
        description=asset.description_snapshot,
        owners=list(owners) if isinstance(owners, list) else [],
        domains=list(domains) if isinstance(domains, list) else [],
        tags=asset.classification_snapshot_json,
        quality=asset.quality_snapshot_json,
        requested_columns=asset.requested_columns_json,
        row_filter_description=asset.row_filter_description,
        requested_date_range=asset.requested_date_range,
        access_level=asset.access_level,
        purpose_specific_notes=asset.purpose_specific_notes,
    )
