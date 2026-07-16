import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Approval, AuditEvent, DataRequest, RequestedAsset
from app.models.enums import RequestStatus
from app.schemas.auth import AuthUser
from app.schemas.requests import (
    RequestDetail,
    RequestDraftCreate,
    RequestDraftUpdate,
    RequestedAssetView,
    RequestListResponse,
    RequestSummary,
    RequestTransitionResponse,
    ResolvedRequestAsset,
)
from app.services.audit import request_timeline
from app.services.authorization import REQUEST_READ_ALL
from app.services.workflow import approval_view, stored_risk


class RequestNotFoundError(Exception):
    pass


class RequestConflictError(Exception):
    pass


class RequestValidationError(Exception):
    pass


def _request_number() -> str:
    return f"DR-{datetime.now(UTC).year}-{uuid.uuid4().hex[:8].upper()}"


def _audit(
    database: Session,
    request_record: DataRequest,
    user: AuthUser,
    action: str,
    correlation_id: str,
    previous: dict[str, object],
    new: dict[str, object],
) -> None:
    database.add(
        AuditEvent(
            request_id=request_record.id,
            actor_id=user.id,
            action=action,
            entity_type="DataRequest",
            entity_id=str(request_record.id),
            previous_value_json=previous,
            new_value_json=new,
            correlation_id=correlation_id,
        )
    )


def _asset_record(request_id: uuid.UUID, asset: ResolvedRequestAsset) -> RequestedAsset:
    return RequestedAsset(
        request_id=request_id,
        openmetadata_entity_id=asset.entity_id,
        entity_type=asset.entity_type,
        fully_qualified_name=asset.fully_qualified_name,
        display_name=asset.display_name,
        description_snapshot=asset.description,
        owner_snapshot_json={"items": asset.owners},
        domain_snapshot_json={"items": asset.domains},
        classification_snapshot_json=asset.tags,
        quality_snapshot_json=asset.quality,
        requested_columns_json=asset.requested_columns,
        row_filter_description=asset.row_filter_description,
        requested_date_range=asset.requested_date_range,
        access_level=asset.access_level,
        purpose_specific_notes=asset.purpose_specific_notes,
    )


def create_draft(
    database: Session,
    payload: RequestDraftCreate,
    resolved_assets: list[ResolvedRequestAsset],
    user: AuthUser,
    correlation_id: str,
) -> DataRequest:
    record = DataRequest(
        request_number=_request_number(),
        requester_id=user.id,
        title=payload.title,
        business_purpose=payload.business_purpose,
        expected_outcome=payload.expected_outcome,
        project_name=payload.project_name,
        existing_reports_insufficient_reason=payload.existing_reports_insufficient_reason,
        department=payload.department or user.department,
        usage_type=payload.usage_type,
        access_type=payload.access_type,
        requested_start_date=payload.requested_start_date,
        requested_end_date=payload.requested_end_date,
        retention_period_days=payload.retention_period_days,
        contains_personal_data=payload.contains_personal_data,
        external_sharing=payload.external_sharing,
        external_recipients=payload.external_recipients,
        data_protection_measures=payload.data_protection_measures,
        estimated_volume=payload.estimated_volume,
        urgency=payload.urgency,
        declarations_json=payload.declarations,
        status=RequestStatus.DRAFT,
        current_step=payload.current_step,
    )
    database.add(record)
    database.flush()
    record.assets = [_asset_record(record.id, asset) for asset in resolved_assets]
    _audit(
        database,
        record,
        user,
        "REQUEST_DRAFT_CREATED",
        correlation_id,
        {},
        {"status": RequestStatus.DRAFT.value, "asset_count": len(resolved_assets)},
    )
    database.commit()
    return get_request_record(database, record.id)


def get_request_record(database: Session, request_id: uuid.UUID) -> DataRequest:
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
        raise RequestNotFoundError
    return record


def _authorize_read(record: DataRequest, user: AuthUser) -> None:
    if record.requester_id != user.id and REQUEST_READ_ALL not in user.permissions:
        raise RequestNotFoundError


def request_detail(database: Session, request_id: uuid.UUID, user: AuthUser) -> RequestDetail:
    record = get_request_record(database, request_id)
    _authorize_read(record, user)
    return _detail(database, record, user)


def list_requests(
    database: Session,
    user: AuthUser,
    request_status: RequestStatus | None,
    page: int,
    page_size: int,
) -> RequestListResponse:
    filters = []
    if REQUEST_READ_ALL not in user.permissions:
        filters.append(DataRequest.requester_id == user.id)
    if request_status is not None:
        filters.append(DataRequest.status == request_status)
    total = int(
        database.scalar(select(func.count()).select_from(DataRequest).where(*filters)) or 0
    )
    records = list(
        database.scalars(
            select(DataRequest)
            .options(selectinload(DataRequest.assets))
            .where(*filters)
            .order_by(DataRequest.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return RequestListResponse(
        items=[
            RequestSummary(
                id=record.id,
                request_number=record.request_number,
                title=record.title,
                department=record.department,
                status=record.status,
                current_step=record.current_step,
                asset_count=len(record.assets),
                updated_at=record.updated_at,
                submitted_at=record.submitted_at,
                version=record.version,
            )
            for record in records
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


def update_draft(
    database: Session,
    request_id: uuid.UUID,
    payload: RequestDraftUpdate,
    resolved_assets: list[ResolvedRequestAsset] | None,
    user: AuthUser,
    correlation_id: str,
) -> DataRequest:
    record = get_request_record(database, request_id)
    if record.requester_id != user.id:
        raise RequestNotFoundError
    if record.status not in {RequestStatus.DRAFT, RequestStatus.NEED_MORE_INFORMATION}:
        raise RequestConflictError("Only drafts or information-requested requests can be edited")
    if record.version != payload.version:
        raise RequestConflictError("The draft was changed in another session")
    changed_fields = payload.model_fields_set - {"version", "assets"}
    field_map = {"declarations": "declarations_json"}
    for field in changed_fields:
        setattr(record, field_map.get(field, field), getattr(payload, field))
    if (
        record.requested_start_date
        and record.requested_end_date
        and record.requested_start_date > record.requested_end_date
    ):
        raise RequestValidationError("requested_start_date must not be after requested_end_date")
    if resolved_assets is not None:
        record.assets.clear()
        database.flush()
        record.assets = [_asset_record(record.id, asset) for asset in resolved_assets]
        changed_fields.add("assets")
    record.version += 1
    _audit(
        database,
        record,
        user,
        "REQUEST_DRAFT_SAVED",
        correlation_id,
        {"version": payload.version},
        {"version": record.version, "changed_fields": sorted(changed_fields)},
    )
    database.commit()
    return get_request_record(database, record.id)


def submit_request(
    database: Session,
    request_id: uuid.UUID,
    version: int,
    user: AuthUser,
    correlation_id: str,
) -> RequestTransitionResponse:
    record = get_request_record(database, request_id)
    if record.requester_id != user.id:
        raise RequestNotFoundError
    if record.status != RequestStatus.DRAFT or record.version != version:
        raise RequestConflictError("Only the current draft version can be submitted")
    missing = _submission_errors(record)
    if missing:
        raise RequestValidationError(", ".join(missing))
    previous = record.status
    record.status = RequestStatus.SUBMITTED
    record.current_step = "submitted"
    record.submitted_at = datetime.now(UTC)
    record.version += 1
    _audit(
        database,
        record,
        user,
        "REQUEST_SUBMITTED",
        correlation_id,
        {"status": previous.value},
        {"status": record.status.value, "version": record.version},
    )
    database.commit()
    return RequestTransitionResponse(
        id=record.id,
        request_number=record.request_number,
        status=record.status,
        version=record.version,
        message="ส่งคำร้องเรียบร้อยแล้ว",
    )


def cancel_request(
    database: Session,
    request_id: uuid.UUID,
    user: AuthUser,
    correlation_id: str,
) -> RequestTransitionResponse:
    record = get_request_record(database, request_id)
    if record.requester_id != user.id:
        raise RequestNotFoundError
    if record.status not in {RequestStatus.DRAFT, RequestStatus.SUBMITTED}:
        raise RequestConflictError("This request can no longer be cancelled")
    previous = record.status
    record.status = RequestStatus.CANCELLED
    record.current_step = "cancelled"
    record.version += 1
    _audit(
        database,
        record,
        user,
        "REQUEST_CANCELLED",
        correlation_id,
        {"status": previous.value},
        {"status": record.status.value, "version": record.version},
    )
    database.commit()
    return RequestTransitionResponse(
        id=record.id,
        request_number=record.request_number,
        status=record.status,
        version=record.version,
        message="ยกเลิกคำร้องแล้ว",
    )


def _submission_errors(record: DataRequest) -> list[str]:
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


def _detail(database: Session, record: DataRequest, user: AuthUser) -> RequestDetail:
    is_owner = record.requester_id == user.id
    risk = stored_risk(record)
    return RequestDetail(
        id=record.id,
        request_number=record.request_number,
        requester_id=record.requester_id,
        requester_name=record.requester.display_name,
        title=record.title,
        business_purpose=record.business_purpose,
        expected_outcome=record.expected_outcome,
        project_name=record.project_name,
        existing_reports_insufficient_reason=record.existing_reports_insufficient_reason,
        department=record.department,
        usage_type=record.usage_type,
        access_type=record.access_type,
        requested_start_date=record.requested_start_date,
        requested_end_date=record.requested_end_date,
        retention_period_days=record.retention_period_days,
        contains_personal_data=record.contains_personal_data,
        external_sharing=record.external_sharing,
        external_recipients=record.external_recipients,
        data_protection_measures=record.data_protection_measures,
        estimated_volume=record.estimated_volume,
        urgency=record.urgency,
        declarations=record.declarations_json,
        risk_level=record.risk_level,
        risk_score=record.risk_score,
        risk_reasons=risk.reasons if risk else [],
        approval_route=risk.approval_route if risk else [],
        estimated_review_hours=record.estimated_review_hours,
        status=record.status,
        current_step=record.current_step,
        version=record.version,
        submitted_at=record.submitted_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
        assets=[
            RequestedAssetView(
                id=asset.id,
                entity_id=asset.openmetadata_entity_id,
                entity_type=asset.entity_type,
                fully_qualified_name=asset.fully_qualified_name,
                display_name=asset.display_name,
                description=asset.description_snapshot,
                owners=list(asset.owner_snapshot_json.get("items", [])),
                domains=list(asset.domain_snapshot_json.get("items", [])),
                tags=asset.classification_snapshot_json,
                quality=asset.quality_snapshot_json,
                requested_columns=asset.requested_columns_json,
                row_filter_description=asset.row_filter_description,
                requested_date_range=asset.requested_date_range,
                access_level=asset.access_level,
                purpose_specific_notes=asset.purpose_specific_notes,
            )
            for asset in record.assets
        ],
        approvals=[approval_view(approval) for approval in record.approvals],
        timeline=request_timeline(database, record.id),
        can_edit=is_owner
        and record.status in {RequestStatus.DRAFT, RequestStatus.NEED_MORE_INFORMATION},
        can_submit=is_owner and record.status == RequestStatus.DRAFT,
        can_resubmit=is_owner and record.status == RequestStatus.NEED_MORE_INFORMATION,
        can_cancel=is_owner and record.status in {RequestStatus.DRAFT, RequestStatus.SUBMITTED},
        can_confirm_receipt=is_owner and record.status == RequestStatus.DELIVERED,
        can_report_issue=is_owner
        and record.status in {RequestStatus.DELIVERED, RequestStatus.IN_USE},
    )
