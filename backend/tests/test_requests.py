from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import User
from app.models.enums import RequestStatus, Role
from app.schemas.requests import RequestDraftCreate, RequestDraftUpdate, ResolvedRequestAsset
from app.services.auth import MOCK_USERS
from app.services.requests import (
    RequestConflictError,
    RequestValidationError,
    create_draft,
    list_requests,
    request_detail,
    submit_request,
    update_draft,
)


def resolved_asset() -> ResolvedRequestAsset:
    return ResolvedRequestAsset(
        entity_id="catalog-asset-id",
        entity_type="table",
        fully_qualified_name="service.db.schema.encounter",
        display_name="Encounter",
        description="Aggregated encounter facts",
        owners=[{"name": "data-owner", "display_name": "Data Owner"}],
        domains=[{"name": "clinical", "display_name": "Clinical"}],
        tags=[],
        quality={"status": "not_verified"},
        requested_columns=["aggregate_metric"],
    )


def add_requester(database: Session) -> None:
    auth_user = MOCK_USERS[0]
    database.add(
        User(
            id=auth_user.id,
            external_id=f"mock:{auth_user.email}",
            email=auth_user.email,
            display_name=auth_user.display_name,
            department=auth_user.department,
            role=Role.REQUESTER,
        )
    )
    database.commit()


def test_draft_autosave_conflict_and_submit_lifecycle() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    auth_user = MOCK_USERS[0]

    with Session(engine) as database:
        add_requester(database)
        draft = create_draft(
            database,
            RequestDraftCreate(department=auth_user.department),
            [resolved_asset()],
            auth_user,
            "create-correlation",
        )
        assert draft.status == RequestStatus.DRAFT
        assert draft.version == 1

        saved = update_draft(
            database,
            draft.id,
            RequestDraftUpdate(
                version=1,
                title="คำร้องข้อมูลสรุปการรับบริการ",
                business_purpose="ใช้วิเคราะห์แนวโน้มเพื่อวางแผนบริการ",
                usage_type="ANALYTICS",
                access_type="SECURE_EXPORT",
                requested_start_date=date(2026, 1, 1),
                requested_end_date=date(2026, 3, 31),
                retention_period_days=90,
                data_protection_measures="จัดเก็บในพื้นที่ควบคุมสิทธิ์",
                declarations={
                    "purpose_only": True,
                    "no_forwarding": True,
                    "protect_personal_data": True,
                    "delete_on_expiry": True,
                    "report_issues": True,
                },
                current_step="review",
            ),
            None,
            auth_user,
            "save-correlation",
        )
        assert saved.version == 2

        try:
            update_draft(
                database,
                draft.id,
                RequestDraftUpdate(version=1, title="stale update"),
                None,
                auth_user,
                "stale-correlation",
            )
        except RequestConflictError:
            database.rollback()
        else:
            raise AssertionError("Expected stale draft update to conflict")

        submitted = submit_request(
            database, draft.id, saved.version, auth_user, "submit-correlation"
        )
        assert submitted.status == RequestStatus.SUBMITTED
        detail = request_detail(database, draft.id, auth_user)
        assert detail.can_edit is False
        assert detail.assets[0].fully_qualified_name == "service.db.schema.encounter"


def test_incomplete_draft_cannot_be_submitted_and_list_is_owned() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    auth_user = MOCK_USERS[0]

    with Session(engine) as database:
        add_requester(database)
        draft = create_draft(
            database,
            RequestDraftCreate(department=auth_user.department),
            [],
            auth_user,
            "create-correlation",
        )

        try:
            submit_request(database, draft.id, 1, auth_user, "submit-correlation")
        except RequestValidationError as exc:
            database.rollback()
            assert "assets" in str(exc)
        else:
            raise AssertionError("Expected incomplete draft submission to fail")

        result = list_requests(database, auth_user, RequestStatus.DRAFT, 1, 20)
        assert result.total == 1
        assert result.items[0].id == draft.id
