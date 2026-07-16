from collections.abc import Generator
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models import AuditEvent, DataRequest, PolicyVersion, RequestedAsset, User
from app.schemas.policies import (
    PolicyDraftCreate,
    PolicyDraftUpdate,
    PolicyPublishRequest,
)
from app.services.auth import MOCK_USERS
from app.services.policies import (
    PolicyConflictError,
    create_policy_draft,
    ensure_default_policy,
    get_policy_version,
    publish_policy,
    rollback_policy,
    simulate_policy,
    update_policy_draft,
)
from app.services.workflow import ActionContext, submit_for_review


def _users(database: Session) -> None:
    database.add_all(
        User(
            id=user.id,
            external_id=f"test:{user.email}",
            email=user.email,
            display_name=user.display_name,
            department=user.department,
            role=user.role,
            active=True,
        )
        for user in MOCK_USERS
    )
    database.commit()


def _request(database: Session) -> DataRequest:
    requester = MOCK_USERS[0]
    record = DataRequest(
        request_number="DR-POLICY-0001",
        requester_id=requester.id,
        title="Sensitive policy simulation",
        business_purpose="Validate the Phase 8 policy engine",
        department=requester.department,
        usage_type="ANALYTICS",
        access_type="SECURE_EXPORT",
        requested_start_date=date(2026, 7, 15),
        requested_end_date=date(2026, 8, 15),
        retention_period_days=90,
        contains_personal_data=True,
        external_sharing=False,
        data_protection_measures="Controlled workspace",
        declarations_json={
            "purpose_only": True,
            "no_forwarding": True,
            "protect_personal_data": True,
            "delete_on_expiry": True,
            "report_issues": True,
        },
        estimated_volume="MEDIUM",
        urgency="NORMAL",
    )
    record.assets.append(
        RequestedAsset(
            openmetadata_entity_id="phase8-sensitive-table",
            entity_type="table",
            fully_qualified_name="service.db.schema.phase8_sensitive",
            display_name="Phase 8 sensitive table",
            description_snapshot="Synthetic test metadata",
            owner_snapshot_json={"items": [{"name": "owner"}]},
            domain_snapshot_json={"items": [{"name": "clinical"}]},
            classification_snapshot_json=[{"name": "PII.Sensitive"}],
            quality_snapshot_json={"status": "available"},
            requested_columns_json=["patient_id"],
        )
    )
    database.add(record)
    database.commit()
    database.refresh(record)
    return record


def test_policy_lifecycle_is_versioned_audited_and_rollback_creates_new_version() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        _users(database)
        assert ensure_default_policy(database) is True
        active = database.scalar(select(PolicyVersion).where(PolicyVersion.status == "PUBLISHED"))
        assert active is not None and active.version == 1
        admin = MOCK_USERS[5]

        draft = create_policy_draft(
            database,
            PolicyDraftCreate(title="Policy v2", based_on_id=active.id),
            admin,
            "create-policy",
        )
        first_rule = draft.risk_rules[0].model_copy(update={"score": 35})
        updated = update_policy_draft(
            database,
            draft.id,
            PolicyDraftUpdate(
                lock_version=draft.lock_version,
                title=draft.title,
                description="Adjusted personal-data score",
                risk_rules=[first_rule, *draft.risk_rules[1:]],
                workflow_rules=draft.workflow_rules,
            ),
            admin,
            "update-policy",
        )
        with pytest.raises(PolicyConflictError, match="changed by another session"):
            update_policy_draft(
                database,
                draft.id,
                PolicyDraftUpdate(
                    lock_version=draft.lock_version,
                    title=draft.title,
                    risk_rules=draft.risk_rules,
                    workflow_rules=draft.workflow_rules,
                ),
                admin,
                "stale-policy",
            )

        published = publish_policy(
            database, updated.id, updated.lock_version, admin, "publish-policy"
        )
        assert published.status == "PUBLISHED"
        assert get_policy_version(database, active.id).status == "RETIRED"
        assert published.risk_rules[0].score == 35

        rolled_back = rollback_policy(database, active.id, admin, "rollback-policy")
        assert rolled_back.version == 3
        assert rolled_back.status == "PUBLISHED"
        assert rolled_back.based_on_id == active.id
        assert get_policy_version(database, published.id).status == "RETIRED"
        actions = set(database.scalars(select(AuditEvent.action)))
        assert {
            "POLICY_DRAFT_CREATED",
            "POLICY_DRAFT_UPDATED",
            "POLICY_PUBLISHED",
            "POLICY_ROLLED_BACK",
        }.issubset(actions)


def test_policy_simulation_uses_draft_rules_without_changing_request() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as database:
        _users(database)
        ensure_default_policy(database)
        active = database.scalar(select(PolicyVersion).where(PolicyVersion.status == "PUBLISHED"))
        assert active is not None
        request_record = _request(database)

        result = simulate_policy(database, active.id, request_record.id)
        assert result.level == "HIGH"
        assert {reason["code"] for reason in result.reasons} >= {
            "PERSONAL_DATA",
            "SENSITIVE_DATA",
            "IDENTIFIER_COLUMNS",
        }
        assert [step["approval_type"] for step in result.approval_route] == [
            "DATA_OWNER",
            "SECURITY_REVIEWER",
        ]
        database.refresh(request_record)
        assert request_record.risk_level is None
        assert request_record.policy_version_id is None

        submitted = submit_for_review(
            database,
            request_record.id,
            request_record.version,
            MOCK_USERS[0],
            ActionContext("phase8-submit", "phase8-submit-1"),
        )
        assert submitted.status.value == "UNDER_REVIEW"
        database.refresh(request_record)
        assert request_record.policy_version_id == active.id
        assert request_record.policy_version_number == 1


def test_policy_api_requires_policy_permissions() -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    database = Session(engine)
    _users(database)
    ensure_default_policy(database)

    def override_database() -> Generator[Session, None, None]:
        yield database

    app.dependency_overrides[get_db] = override_database
    try:
        with TestClient(app) as client:
            requester = client.post(
                "/api/auth/mock-login", json={"user_id": str(MOCK_USERS[0].id)}
            )
            assert requester.status_code == 200
            assert client.get("/api/admin/policies").status_code == 403

            admin = client.post(
                "/api/auth/mock-login", json={"user_id": str(MOCK_USERS[5].id)}
            )
            assert admin.status_code == 200
            listing = client.get("/api/admin/policies")
            assert listing.status_code == 200
            active_id = listing.json()["active_version_id"]
            created = client.post(
                "/api/admin/policies",
                json={"title": "API draft", "based_on_id": active_id},
            )
            assert created.status_code == 201
            policy = created.json()
            published = client.post(
                f"/api/admin/policies/{policy['id']}/publish",
                json=PolicyPublishRequest(lock_version=policy["lock_version"]).model_dump(),
            )
            assert published.status_code == 200
            assert published.json()["status"] == "PUBLISHED"
    finally:
        app.dependency_overrides.clear()
        database.close()
