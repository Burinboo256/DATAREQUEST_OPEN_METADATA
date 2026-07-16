import uuid
from datetime import UTC, date, datetime
from typing import Protocol

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.models import DataRequest, ProvisioningTask, User
from app.models.enums import RequestStatus, Role
from app.schemas.auth import AuthUser
from app.schemas.provisioning import (
    ProvisioningCompleteRequest,
    ProvisioningDeliverRequest,
    ProvisioningListResponse,
    ProvisioningTaskUpdate,
    ProvisioningTaskView,
    ProvisioningTransitionResponse,
)
from app.services.audit import find_idempotent_event, record_audit
from app.services.notifications import DatabaseNotificationProvider
from app.services.workflow import ActionContext


class ProvisioningNotFoundError(Exception):
    pass


class ProvisioningConflictError(Exception):
    pass


class ProvisioningValidationError(Exception):
    pass


class ProvisioningAdapter(Protocol):
    def grant_database_role(self, config: dict[str, object]) -> str: ...

    def revoke_database_role(self, config: dict[str, object]) -> str: ...

    def grant_dashboard_access(self, config: dict[str, object]) -> str: ...

    def create_secure_export(self, config: dict[str, object]) -> str: ...

    def verify_access(self, config: dict[str, object]) -> str: ...

    def schedule_revocation(self, config: dict[str, object]) -> str: ...


class MockProvisioningAdapter:
    def grant_database_role(self, config: dict[str, object]) -> str:
        return "Mock database role grant recorded"

    def revoke_database_role(self, config: dict[str, object]) -> str:
        return "Mock database role revocation recorded"

    def grant_dashboard_access(self, config: dict[str, object]) -> str:
        return "Mock dashboard access recorded"

    def create_secure_export(self, config: dict[str, object]) -> str:
        return "Mock secure export recorded"

    def verify_access(self, config: dict[str, object]) -> str:
        return "Mock access verification passed"

    def schedule_revocation(self, config: dict[str, object]) -> str:
        return "Mock revocation schedule recorded"


def create_for_approved_request(database: Session, request_record: DataRequest) -> ProvisioningTask:
    existing = database.scalar(
        select(ProvisioningTask).where(ProvisioningTask.request_id == request_record.id)
    )
    if existing is not None:
        return existing
    assignee = _it_user(database)
    task = ProvisioningTask(
        request_id=request_record.id,
        assignee_id=assignee.id if assignee else None,
        assignee=assignee,
        task_type=request_record.access_type or "DATA_ACCESS",
        status="TODO",
        delivery_method=request_record.access_type,
        access_start_at=_as_datetime(request_record.requested_start_date),
        access_expires_at=_as_datetime(request_record.requested_end_date),
        technical_conditions=_approved_conditions(request_record),
    )
    database.add(task)
    database.flush()
    if assignee:
        DatabaseNotificationProvider(database).send_in_app(
            assignee.id,
            request_record.id,
            "PROVISIONING_ASSIGNED",
            "Provisioning assigned",
            f"{request_record.request_number} is ready for provisioning.",
        )
    return task


def list_tasks(
    database: Session,
    user: AuthUser,
    task_status: str | None,
    page: int,
    page_size: int,
) -> ProvisioningListResponse:
    filters = []
    if user.role != Role.ADMIN:
        filters.append(ProvisioningTask.assignee_id == user.id)
    if task_status:
        filters.append(ProvisioningTask.status == task_status)
    total = int(
        database.scalar(select(func.count()).select_from(ProvisioningTask).where(*filters)) or 0
    )
    records = list(
        database.scalars(
            _task_query()
            .where(*filters)
            .order_by(ProvisioningTask.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return ProvisioningListResponse(
        items=[_view(record) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


def task_detail(database: Session, task_id: uuid.UUID, user: AuthUser) -> ProvisioningTaskView:
    record = _task(database, task_id)
    _authorize(record, user)
    return _view(record)


def update_task(
    database: Session,
    task_id: uuid.UUID,
    payload: ProvisioningTaskUpdate,
    user: AuthUser,
    context: ActionContext,
) -> ProvisioningTaskView:
    record = _task(database, task_id)
    _authorize(record, user)
    if record.version != payload.version:
        raise ProvisioningConflictError("The provisioning task was changed in another session")
    if payload.status and payload.status != record.status:
        allowed = {
            "TODO": {"IN_PROGRESS", "CANCELLED"},
            "IN_PROGRESS": {"BLOCKED", "FAILED", "CANCELLED"},
            "BLOCKED": {"IN_PROGRESS", "CANCELLED"},
            "FAILED": {"IN_PROGRESS", "CANCELLED"},
        }
        if payload.status not in allowed.get(record.status, set()):
            raise ProvisioningConflictError(
                f"Provisioning cannot transition from {record.status} to {payload.status}"
            )
    previous_status = record.status
    fields = payload.model_fields_set - {"version"}
    mapping = {"delivery_config": "delivery_config_json"}
    for field in fields:
        setattr(record, mapping.get(field, field), getattr(payload, field))
    if record.status == "IN_PROGRESS":
        record.request.status = RequestStatus.PROVISIONING
        record.request.current_step = "provisioning"
    elif record.status == "BLOCKED":
        record.request.status = RequestStatus.PROVISIONING_BLOCKED
        record.request.current_step = "provisioning_blocked"
    record.version += 1
    record.request.version += 1
    _audit(database, record, user, context, "PROVISIONING_UPDATED", previous_status)
    database.commit()
    return task_detail(database, task_id, user)


def complete_task(
    database: Session,
    task_id: uuid.UUID,
    payload: ProvisioningCompleteRequest,
    user: AuthUser,
    context: ActionContext,
    adapter: ProvisioningAdapter | None = None,
) -> ProvisioningTransitionResponse:
    duplicate = _duplicate(database, user, "PROVISIONING_READY", context)
    if duplicate:
        return duplicate
    record = _task(database, task_id)
    _authorize(record, user)
    if record.version != payload.version or record.status not in {"IN_PROGRESS", "BLOCKED"}:
        raise ProvisioningConflictError("Only the current active task can be completed")
    adapter = adapter or MockProvisioningAdapter()
    adapter_result = adapter.verify_access(record.delivery_config_json)
    record.validation_result = f"{payload.validation_result}\n{adapter_result}"
    record.completion_evidence = payload.completion_evidence
    record.completion_notes = payload.completion_notes
    record.completed_at = datetime.now(UTC)
    record.status = "READY"
    record.version += 1
    record.request.status = RequestStatus.READY_FOR_DELIVERY
    record.request.current_step = "ready_for_delivery"
    record.request.version += 1
    _audit(database, record, user, context, "PROVISIONING_READY", "IN_PROGRESS")
    DatabaseNotificationProvider(database).send_in_app(
        record.request.requester_id,
        record.request_id,
        "DATA_READY",
        "Data is ready for delivery",
        f"{record.request.request_number} passed provisioning validation.",
    )
    database.commit()
    return _transition(record, "Provisioning completed and ready for delivery")


def deliver_task(
    database: Session,
    task_id: uuid.UUID,
    payload: ProvisioningDeliverRequest,
    user: AuthUser,
    context: ActionContext,
) -> ProvisioningTransitionResponse:
    duplicate = _duplicate(database, user, "DATA_DELIVERED", context)
    if duplicate:
        return duplicate
    record = _task(database, task_id)
    _authorize(record, user)
    if record.version != payload.version or record.status != "READY":
        raise ProvisioningConflictError("Only a ready task can be delivered")
    record.delivery_location = payload.delivery_location
    record.completion_evidence = payload.completion_evidence
    record.completion_notes = payload.completion_notes
    record.delivered_at = datetime.now(UTC)
    record.status = "DELIVERED"
    record.version += 1
    record.request.status = RequestStatus.DELIVERED
    record.request.current_step = "delivered"
    record.request.delivered_at = record.delivered_at
    record.request.version += 1
    _audit(database, record, user, context, "DATA_DELIVERED", "READY")
    DatabaseNotificationProvider(database).send_in_app(
        record.request.requester_id,
        record.request_id,
        "DATA_DELIVERED",
        "Data delivered",
        f"{record.request.request_number} is ready for receipt confirmation.",
    )
    database.commit()
    return _transition(record, "Data delivered")


def confirm_receipt(
    database: Session,
    request_id: uuid.UUID,
    version: int,
    user: AuthUser,
    context: ActionContext,
) -> ProvisioningTransitionResponse:
    duplicate = _duplicate(database, user, "DELIVERY_CONFIRMED", context)
    if duplicate:
        return duplicate
    record = database.scalar(
        _task_query().where(ProvisioningTask.request_id == request_id)
    )
    if record is None or record.request.requester_id != user.id:
        raise ProvisioningNotFoundError
    if record.request.version != version or record.request.status != RequestStatus.DELIVERED:
        raise ProvisioningConflictError("Only the current delivered request can be confirmed")
    record.request.status = RequestStatus.IN_USE
    record.request.current_step = "in_use"
    record.request.version += 1
    _audit(database, record, user, context, "DELIVERY_CONFIRMED", "DELIVERED")
    if record.assignee_id:
        DatabaseNotificationProvider(database).send_in_app(
            record.assignee_id,
            record.request_id,
            "DELIVERY_CONFIRMED",
            "Delivery confirmed",
            f"{record.request.request_number} was confirmed by the requester.",
        )
    database.commit()
    return _transition(record, "Delivery receipt confirmed")


def _task_query() -> Select[tuple[ProvisioningTask]]:
    return select(ProvisioningTask).options(
        selectinload(ProvisioningTask.assignee),
        selectinload(ProvisioningTask.request).selectinload(DataRequest.requester),
    )


def _task(database: Session, task_id: uuid.UUID) -> ProvisioningTask:
    record = database.scalar(_task_query().where(ProvisioningTask.id == task_id))
    if record is None:
        raise ProvisioningNotFoundError
    return record


def _authorize(record: ProvisioningTask, user: AuthUser) -> None:
    if user.role != Role.ADMIN and record.assignee_id != user.id:
        raise ProvisioningNotFoundError


def _it_user(database: Session) -> User | None:
    preferred = database.scalar(
        select(User).where(
            User.active.is_(True),
            User.role == Role.IT_PROVISIONER,
            User.email == "it@autogov.local",
        )
    )
    if preferred:
        return preferred
    return database.scalar(
        select(User)
        .where(User.active.is_(True), User.role == Role.IT_PROVISIONER)
        .order_by(User.created_at, User.id)
    )


def _approved_conditions(request_record: DataRequest) -> str | None:
    conditions = [
        approval.conditions_json
        for approval in request_record.approvals
        if approval.conditions_json
    ]
    return str(conditions) if conditions else None


def _as_datetime(value: date | None) -> datetime | None:
    if value is None:
        return None
    return datetime.combine(value, datetime.min.time(), tzinfo=UTC)


def _audit(
    database: Session,
    record: ProvisioningTask,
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
        entity_type="ProvisioningTask",
        entity_id=str(record.id),
        correlation_id=context.correlation_id,
        previous={"task_status": previous_status},
        new={
            "task_status": record.status,
            "request_status": record.request.status.value,
            "task_version": record.version,
            "request_version": record.request.version,
        },
        idempotency_key=context.idempotency_key,
        source_ip=context.source_ip,
        user_agent=context.user_agent,
    )


def _duplicate(
    database: Session, user: AuthUser, action: str, context: ActionContext
) -> ProvisioningTransitionResponse | None:
    event = find_idempotent_event(database, user.id, action, context.idempotency_key)
    if event is None:
        return None
    record = database.scalar(
        _task_query().where(ProvisioningTask.id == uuid.UUID(event.entity_id))
    )
    return _transition(record, "Action already processed") if record else None


def _transition(record: ProvisioningTask, message: str) -> ProvisioningTransitionResponse:
    return ProvisioningTransitionResponse(
        task_id=record.id,
        request_id=record.request_id,
        request_status=record.request.status,
        task_status=record.status,  # type: ignore[arg-type]
        request_version=record.request.version,
        task_version=record.version,
        message=message,
    )


def _view(record: ProvisioningTask) -> ProvisioningTaskView:
    return ProvisioningTaskView(
        id=record.id,
        request_id=record.request_id,
        request_number=record.request.request_number,
        request_title=record.request.title,
        requester_name=record.request.requester.display_name,
        assignee_id=record.assignee_id,
        assignee_name=record.assignee.display_name if record.assignee else None,
        task_type=record.task_type,
        status=record.status,  # type: ignore[arg-type]
        request_status=record.request.status,
        delivery_method=record.delivery_method,
        delivery_location=record.delivery_location,
        access_start_at=record.access_start_at,
        access_expires_at=record.access_expires_at,
        technical_conditions=record.technical_conditions,
        delivery_config=record.delivery_config_json,
        validation_result=record.validation_result,
        completion_evidence=record.completion_evidence,
        blocked_reason=record.blocked_reason,
        completion_notes=record.completion_notes,
        completed_at=record.completed_at,
        delivered_at=record.delivered_at,
        version=record.version,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
