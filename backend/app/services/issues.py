import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import DataIssue, DataRequest, MetadataChangeProposal, User
from app.models.enums import RequestStatus, Role
from app.schemas.auth import AuthUser
from app.schemas.issues import (
    IssueAssigneeView,
    IssueCreate,
    IssueListResponse,
    IssueResolve,
    IssueUpdate,
    IssueView,
    MetadataProposalCreate,
    MetadataProposalListResponse,
    MetadataProposalView,
)
from app.services.audit import find_idempotent_event, record_audit
from app.services.authorization import ISSUE_MANAGE
from app.services.notifications import DatabaseNotificationProvider
from app.services.workflow import ActionContext


class IssueNotFoundError(Exception):
    pass


class IssueConflictError(Exception):
    pass


class IssueValidationError(Exception):
    pass


def list_issue_assignees(database: Session) -> list[IssueAssigneeView]:
    users = database.scalars(
        select(User)
        .where(User.active.is_(True), User.role == Role.DATA_STEWARD)
        .order_by(User.display_name)
    )
    return [
        IssueAssigneeView(id=user.id, display_name=user.display_name, department=user.department)
        for user in users
    ]


def create_issue(
    database: Session,
    payload: IssueCreate,
    user: AuthUser,
    context: ActionContext,
) -> IssueView:
    duplicate = _duplicate_issue(database, user, "ISSUE_REPORTED", context)
    if duplicate:
        return _view(duplicate)
    request_record = database.scalar(
        select(DataRequest)
        .options(selectinload(DataRequest.assets), selectinload(DataRequest.requester))
        .where(DataRequest.id == payload.request_id)
    )
    if request_record is None or request_record.requester_id != user.id:
        raise IssueNotFoundError
    if request_record.status not in {RequestStatus.DELIVERED, RequestStatus.IN_USE}:
        raise IssueConflictError("Issues can be reported only for delivered or in-use requests")
    asset = None
    if payload.requested_asset_id:
        asset = next(
            (item for item in request_record.assets if item.id == payload.requested_asset_id), None
        )
        if asset is None:
            raise IssueValidationError("The selected asset does not belong to this request")
    steward = _steward(database)
    previous_status = request_record.status
    issue = DataIssue(
        request_id=request_record.id,
        request=request_record,
        requested_asset_id=asset.id if asset else None,
        requested_asset=asset,
        reporter_id=user.id,
        reporter=request_record.requester,
        category=payload.category,
        severity=payload.severity,
        title=payload.title,
        description=payload.description,
        expected_result=payload.expected_result,
        actual_result=payload.actual_result,
        observed_at=payload.observed_at,
        work_blocked=payload.work_blocked,
        priority="HIGH" if payload.work_blocked else "NORMAL",
        status="OPEN",
        assigned_steward_id=steward.id if steward else None,
        assigned_steward=steward,
    )
    database.add(issue)
    database.flush()
    request_record.status = RequestStatus.ISSUE_REPORTED
    request_record.current_step = "issue_reported"
    request_record.version += 1
    record_audit(
        database,
        request_id=request_record.id,
        actor_id=user.id,
        action="ISSUE_REPORTED",
        entity_type="DataIssue",
        entity_id=str(issue.id),
        correlation_id=context.correlation_id,
        previous={"request_status": previous_status.value},
        new={
            "request_status": request_record.status.value,
            "issue_status": issue.status,
            "severity": issue.severity,
            "work_blocked": issue.work_blocked,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    if steward:
        DatabaseNotificationProvider(database).send_in_app(
            steward.id,
            request_record.id,
            "ISSUE_ASSIGNED",
            "Data issue assigned",
            f"An issue for {request_record.request_number} requires investigation.",
        )
    database.commit()
    return issue_detail(database, issue.id, user)


def list_issues(
    database: Session,
    user: AuthUser,
    issue_status: str | None,
    page: int,
    page_size: int,
) -> IssueListResponse:
    filters = []
    if ISSUE_MANAGE not in user.permissions:
        filters.append(DataIssue.reporter_id == user.id)
    if issue_status:
        filters.append(DataIssue.status == issue_status)
    total = int(
        database.scalar(select(func.count()).select_from(DataIssue).where(*filters)) or 0
    )
    records = list(
        database.scalars(
            _issue_query()
            .where(*filters)
            .order_by(DataIssue.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return IssueListResponse(
        items=[_view(record) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def issue_detail(database: Session, issue_id: uuid.UUID, user: AuthUser) -> IssueView:
    record = _issue(database, issue_id)
    if ISSUE_MANAGE not in user.permissions and record.reporter_id != user.id:
        raise IssueNotFoundError
    return _view(record)


def update_issue(
    database: Session,
    issue_id: uuid.UUID,
    payload: IssueUpdate,
    user: AuthUser,
    context: ActionContext,
) -> IssueView:
    record = _issue(database, issue_id)
    if record.version != payload.version:
        raise IssueConflictError("The issue was changed in another session")
    if record.status in {"RESOLVED", "CANCELLED"}:
        raise IssueConflictError("Closed issues cannot be updated")
    previous_status = record.status
    if payload.assigned_steward_id:
        steward = database.scalar(
            select(User).where(
                User.id == payload.assigned_steward_id,
                User.active.is_(True),
                User.role.in_([Role.DATA_STEWARD, Role.ADMIN]),
            )
        )
        if steward is None:
            raise IssueValidationError("The selected user cannot investigate issues")
        record.assigned_steward_id = steward.id
        record.assigned_steward = steward
    for field in payload.model_fields_set - {"version", "assigned_steward_id"}:
        setattr(record, field, getattr(payload, field))
    if record.status == "INVESTIGATING":
        record.request.status = RequestStatus.INVESTIGATING
        record.request.current_step = "investigating"
    record.version += 1
    record.request.version += 1
    _issue_audit(database, record, user, context, "ISSUE_UPDATED", previous_status)
    database.commit()
    return issue_detail(database, issue_id, user)


def resolve_issue(
    database: Session,
    issue_id: uuid.UUID,
    payload: IssueResolve,
    user: AuthUser,
    context: ActionContext,
) -> IssueView:
    duplicate = _duplicate_issue(database, user, "ISSUE_RESOLVED", context)
    if duplicate:
        return _view(duplicate)
    record = _issue(database, issue_id)
    if record.version != payload.version or record.status not in {"OPEN", "INVESTIGATING"}:
        raise IssueConflictError("Only the current open issue can be resolved")
    previous_status = record.status
    record.root_cause = payload.root_cause
    record.resolution = payload.resolution
    record.metadata_update_required = payload.metadata_update_required
    record.status = "RESOLVED"
    record.resolved_at = datetime.now(UTC)
    record.version += 1
    record.request.status = RequestStatus.CLOSED if payload.close_request else RequestStatus.IN_USE
    record.request.current_step = "closed" if payload.close_request else "in_use"
    record.request.closed_at = datetime.now(UTC) if payload.close_request else None
    record.request.version += 1
    _issue_audit(database, record, user, context, "ISSUE_RESOLVED", previous_status)
    DatabaseNotificationProvider(database).send_in_app(
        record.reporter_id,
        record.request_id,
        "ISSUE_RESOLVED",
        "Data issue resolved",
        f"The issue for {record.request.request_number} has been resolved.",
    )
    database.commit()
    return issue_detail(database, issue_id, user)


def create_metadata_proposal(
    database: Session,
    issue_id: uuid.UUID,
    payload: MetadataProposalCreate,
    user: AuthUser,
    context: ActionContext,
) -> MetadataProposalView:
    issue = _issue(database, issue_id)
    if issue.requested_asset is None:
        raise IssueValidationError("A metadata proposal requires a related asset")
    proposal = MetadataChangeProposal(
        issue_id=issue.id,
        issue=issue,
        request_id=issue.request_id,
        requested_asset_id=issue.requested_asset_id,
        requested_asset=issue.requested_asset,
        proposed_by_id=user.id,
        proposed_by=database.get(User, user.id),
        change_type=payload.change_type,
        target_fqn=issue.requested_asset.fully_qualified_name,
        current_value_json=payload.current_value,
        proposed_value_json=payload.proposed_value,
        justification=payload.justification,
        status="PROPOSED",
    )
    issue.metadata_update_required = True
    database.add(proposal)
    database.flush()
    record_audit(
        database,
        request_id=issue.request_id,
        actor_id=user.id,
        action="METADATA_CHANGE_PROPOSED",
        entity_type="MetadataChangeProposal",
        entity_id=str(proposal.id),
        correlation_id=context.correlation_id,
        previous={},
        new={"status": "PROPOSED", "change_type": proposal.change_type},
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )
    database.commit()
    return _proposal_view(_proposal(database, proposal.id))


def list_metadata_proposals(
    database: Session, page: int, page_size: int
) -> MetadataProposalListResponse:
    total = int(database.scalar(select(func.count()).select_from(MetadataChangeProposal)) or 0)
    records = list(
        database.scalars(
            _proposal_query()
            .order_by(MetadataChangeProposal.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return MetadataProposalListResponse(
        items=[_proposal_view(record) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def _issue_query() -> Select[tuple[DataIssue]]:
    return select(DataIssue).options(
        selectinload(DataIssue.request),
        selectinload(DataIssue.reporter),
        selectinload(DataIssue.assigned_steward),
        selectinload(DataIssue.requested_asset),
    )


def _issue(database: Session, issue_id: uuid.UUID) -> DataIssue:
    record = database.scalar(_issue_query().where(DataIssue.id == issue_id))
    if record is None:
        raise IssueNotFoundError
    return record


def _steward(database: Session) -> User | None:
    preferred = database.scalar(
        select(User).where(
            User.active.is_(True),
            User.role == Role.DATA_STEWARD,
            User.email == "steward@autogov.local",
        )
    )
    return preferred or database.scalar(
        select(User)
        .where(User.active.is_(True), User.role == Role.DATA_STEWARD)
        .order_by(User.created_at, User.id)
    )


def _issue_audit(
    database: Session,
    record: DataIssue,
    user: AuthUser,
    context: ActionContext,
    action: str,
    previous_status: str,
) -> None:
    record_audit(
        database,
        request_id=record.request_id,
        actor_id=user.id,
        action=action,
        entity_type="DataIssue",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"issue_status": previous_status},
        new={
            "issue_status": record.status,
            "request_status": record.request.status.value,
            "issue_version": record.version,
            "request_version": record.request.version,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )


def _duplicate_issue(
    database: Session, user: AuthUser, action: str, context: ActionContext
) -> DataIssue | None:
    event = find_idempotent_event(database, user.id, action, context.idempotency_key)
    if event is None or event.entity_type != "DataIssue":
        return None
    try:
        return _issue(database, uuid.UUID(event.entity_id))
    except (IssueNotFoundError, ValueError):
        return None


def _proposal_query() -> Select[tuple[MetadataChangeProposal]]:
    return select(MetadataChangeProposal).options(
        selectinload(MetadataChangeProposal.proposed_by),
        selectinload(MetadataChangeProposal.requested_asset),
    )


def _proposal(database: Session, proposal_id: uuid.UUID) -> MetadataChangeProposal:
    record = database.scalar(
        _proposal_query().where(MetadataChangeProposal.id == proposal_id)
    )
    if record is None:
        raise IssueNotFoundError
    return record


def _proposal_view(record: MetadataChangeProposal) -> MetadataProposalView:
    return MetadataProposalView(
        id=record.id,
        issue_id=record.issue_id,
        request_id=record.request_id,
        requested_asset_id=record.requested_asset_id,
        proposed_by_id=record.proposed_by_id,
        proposed_by_name=record.proposed_by.display_name,
        change_type=record.change_type,
        target_fqn=record.target_fqn,
        current_value=record.current_value_json,
        proposed_value=record.proposed_value_json,
        justification=record.justification,
        status=record.status,
        review_comments=record.review_comments,
        version=record.version,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _view(record: DataIssue) -> IssueView:
    return IssueView(
        id=record.id,
        request_id=record.request_id,
        request_number=record.request.request_number,
        request_title=record.request.title,
        request_status=record.request.status,
        requested_asset_id=record.requested_asset_id,
        asset_name=record.requested_asset.display_name if record.requested_asset else None,
        reporter_id=record.reporter_id,
        reporter_name=record.reporter.display_name,
        assigned_steward_id=record.assigned_steward_id,
        assigned_steward_name=(
            record.assigned_steward.display_name if record.assigned_steward else None
        ),
        category=record.category,
        severity=record.severity,
        priority=record.priority,
        title=record.title,
        description=record.description,
        expected_result=record.expected_result,
        actual_result=record.actual_result,
        observed_at=record.observed_at,
        work_blocked=record.work_blocked,
        status=record.status,  # type: ignore[arg-type]
        investigation_notes=record.investigation_notes,
        root_cause=record.root_cause,
        resolution=record.resolution,
        metadata_update_required=record.metadata_update_required,
        resolved_at=record.resolved_at,
        version=record.version,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
