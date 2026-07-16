from datetime import date

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.database.base import Base
from app.models import Approval, Notification, User
from app.models.enums import RequestStatus
from app.schemas.requests import RequestDraftCreate, ResolvedRequestAsset
from app.schemas.workflow import WorkflowActionRequest
from app.services.approvals import approval_detail, approve
from app.services.auth import MOCK_USERS
from app.services.requests import create_draft
from app.services.workflow import ActionContext, submit_for_review


def _asset() -> ResolvedRequestAsset:
    return ResolvedRequestAsset(
        entity_id="sensitive-table",
        entity_type="table",
        fully_qualified_name="service.db.schema.sensitive_table",
        display_name="Sensitive table",
        description="Contains sensitive data",
        owners=[{"name": "owner", "display_name": "Data Owner"}],
        domains=[{"name": "clinical", "display_name": "Clinical"}],
        tags=[
            {
                "fully_qualified_name": "PII.Sensitive",
                "name": "Sensitive",
                "source": "Classification",
            }
        ],
        quality={"status": "available", "message": "Quality checks passed"},
        requested_columns=["patient_id"],
    )


def _users(database: Session) -> None:
    database.add_all(
        User(
            id=user.id,
            external_id=f"test:{user.email}",
            email=user.email,
            display_name=user.display_name,
            department=user.department,
            role=user.role,
        )
        for user in MOCK_USERS
    )
    database.commit()


def test_submit_creates_explainable_high_risk_route_and_notifications() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    requester, owner, _, _, security, *_ = MOCK_USERS

    with Session(engine) as database:
        _users(database)
        draft = create_draft(
            database,
            RequestDraftCreate(
                title="Sensitive access request",
                business_purpose="Analyze a synthetic clinical cohort",
                department=requester.department,
                usage_type="ANALYTICS",
                access_type="SECURE_EXPORT",
                requested_start_date=date(2026, 7, 15),
                requested_end_date=date(2026, 8, 15),
                retention_period_days=90,
                contains_personal_data=True,
                external_sharing=True,
                external_recipients="Synthetic security test",
                data_protection_measures="Masked export in a controlled workspace",
                declarations={
                    "purpose_only": True,
                    "no_forwarding": True,
                    "protect_personal_data": True,
                    "delete_on_expiry": True,
                    "report_issues": True,
            },
            ),
            [_asset()],
            requester,
            "create",
        )
        submitted = submit_for_review(
            database,
            draft.id,
            draft.version,
            requester,
            ActionContext("submit", "submit-1"),
        )
        assert submitted.status == RequestStatus.UNDER_REVIEW

        request_record = database.get(type(draft), draft.id)
        assert request_record is not None
        assert request_record.risk_level == "HIGH"
        assert request_record.risk_reasons_json
        approvals = list(database.scalars(select(Approval).where(Approval.request_id == draft.id)))
        assert [approval.approval_type for approval in approvals] == [
            "DATA_OWNER",
            "SECURITY_REVIEWER",
        ]
        assert approvals[0].status == "PENDING"
        assert approvals[1].status == "WAITING"
        assert (
            database.scalar(select(Notification).where(Notification.user_id == owner.id))
            is not None
        )

        detail = approval_detail(database, approvals[0].id, owner)
        assert detail.can_decide is True
        owner_decision = approve(
            database,
            approvals[0].id,
            WorkflowActionRequest(version=submitted.version),
            owner,
            ActionContext("owner-approve", "owner-1"),
        )
        assert owner_decision.status == RequestStatus.UNDER_REVIEW
        assert owner_decision.version == submitted.version + 1

        security_approval = database.scalar(
            select(Approval).where(
                Approval.request_id == draft.id,
                Approval.approval_type == "SECURITY_REVIEWER",
            )
        )
        assert security_approval is not None
        final = approve(
            database,
            security_approval.id,
            WorkflowActionRequest(version=owner_decision.version),
            security,
            ActionContext("security-approve", "security-1"),
        )
        assert final.status == RequestStatus.APPROVED
