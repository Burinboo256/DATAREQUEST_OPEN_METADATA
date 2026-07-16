import csv
import io
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent, User
from app.schemas.audit import AuditListResponse
from app.schemas.workflow import AuditEventView


def record_audit(
    database: Session,
    *,
    request_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: str,
    correlation_id: str,
    previous: dict[str, object] | None = None,
    new: dict[str, object] | None = None,
    idempotency_key: str | None = None,
    source_ip: str | None = None,
    user_agent: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        request_id=request_id,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        previous_value_json=previous or {},
        new_value_json=new or {},
        source_ip=source_ip,
        user_agent=user_agent,
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
    )
    database.add(event)
    return event


def find_idempotent_event(
    database: Session, actor_id: uuid.UUID, action: str, idempotency_key: str | None
) -> AuditEvent | None:
    if not idempotency_key:
        return None
    return database.scalar(
        select(AuditEvent).where(
            AuditEvent.actor_id == actor_id,
            AuditEvent.action == action,
            AuditEvent.idempotency_key == idempotency_key,
        )
    )


def request_timeline(database: Session, request_id: uuid.UUID) -> list[AuditEventView]:
    records = list(
        database.scalars(
            select(AuditEvent)
            .where(AuditEvent.request_id == request_id)
            .order_by(AuditEvent.created_at, AuditEvent.id)
        )
    )
    return _views(database, records)


def list_audit_events(
    database: Session,
    request_id: uuid.UUID | None,
    action: str | None,
    page: int,
    page_size: int,
) -> AuditListResponse:
    filters = []
    if request_id:
        filters.append(AuditEvent.request_id == request_id)
    if action:
        filters.append(AuditEvent.action == action)
    total = int(
        database.scalar(select(func.count()).select_from(AuditEvent).where(*filters)) or 0
    )
    records = list(
        database.scalars(
            select(AuditEvent)
            .where(*filters)
            .order_by(AuditEvent.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return AuditListResponse(
        items=_views(database, records), total=total, page=page, page_size=page_size
    )


def export_audit_csv(
    database: Session, request_id: uuid.UUID | None, action: str | None
) -> str:
    filters = []
    if request_id:
        filters.append(AuditEvent.request_id == request_id)
    if action:
        filters.append(AuditEvent.action == action)
    records = list(
        database.scalars(
            select(AuditEvent)
            .where(*filters)
            .order_by(AuditEvent.created_at.desc())
            .limit(10000)
        )
    )
    views = _views(database, records)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "created_at",
            "request_id",
            "actor",
            "action",
            "entity_type",
            "entity_id",
            "correlation_id",
        ]
    )
    for record, view in zip(records, views, strict=True):
        writer.writerow(
            [
                _csv_safe(view.created_at.isoformat()),
                _csv_safe(str(record.request_id or "")),
                _csv_safe(view.actor_name or "System"),
                _csv_safe(view.action),
                _csv_safe(view.entity_type),
                _csv_safe(view.entity_id),
                _csv_safe(view.correlation_id),
            ]
        )
    return output.getvalue()


def _views(database: Session, records: list[AuditEvent]) -> list[AuditEventView]:
    actor_ids = {record.actor_id for record in records if record.actor_id}
    actors = {
        user.id: user.display_name
        for user in database.scalars(select(User).where(User.id.in_(actor_ids)))
    }
    return [
        AuditEventView(
            id=record.id,
            actor_id=record.actor_id,
            actor_name=actors.get(record.actor_id) if record.actor_id else None,
            action=record.action,
            entity_type=record.entity_type,
            entity_id=record.entity_id,
            previous=record.previous_value_json,
            new=record.new_value_json,
            correlation_id=record.correlation_id,
            created_at=record.created_at,
        )
        for record in records
    ]


def _csv_safe(value: str) -> str:
    return f"'{value}" if value.startswith(("=", "+", "-", "@")) else value
