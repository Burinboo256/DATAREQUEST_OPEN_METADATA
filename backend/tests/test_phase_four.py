import base64
import time
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.database.base import Base
from app.models import AuditEvent, DataRequest, Notification, RequestedAsset, User
from app.models.enums import RequestStatus
from app.schemas.issues import (
    IssueAttachmentCreate,
    IssueCreate,
    IssueResolve,
    IssueUpdate,
    MetadataProposalCreate,
)
from app.schemas.provisioning import (
    ProvisioningCompleteRequest,
    ProvisioningDeliverRequest,
    ProvisioningTaskUpdate,
)
from app.services.attachments import attachment_file, create_issue_attachment
from app.services.auth import MOCK_USERS
from app.services.issues import (
    create_issue,
    create_metadata_proposal,
    resolve_issue,
    update_issue,
)
from app.services.provisioning import (
    complete_task,
    confirm_receipt,
    create_for_approved_request,
    deliver_task,
    update_task,
)
from app.services.workflow import ActionContext


def _users(database: Session) -> None:
    database.add_all(
        User(
            id=user.id,
            external_id=f"phase4:{user.email}",
            email=user.email,
            display_name=user.display_name,
            department=user.department,
            role=user.role,
        )
        for user in MOCK_USERS
    )
    database.commit()


def test_provision_delivery_issue_and_metadata_proposal_lifecycle(tmp_path: Path) -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    requester, _, steward, it_user, *_ = MOCK_USERS

    with Session(engine) as database:
        _users(database)
        request_record = DataRequest(
            request_number="DR-2026-PHASE4",
            requester_id=requester.id,
            title="Phase 4 synthetic request",
            business_purpose="Verify delivery and issue lifecycle",
            department=requester.department,
            usage_type="ANALYTICS",
            access_type="SECURE_EXPORT",
            requested_start_date=date(2026, 7, 15),
            requested_end_date=date(2026, 8, 15),
            retention_period_days=30,
            data_protection_measures="Controlled workspace",
            status=RequestStatus.APPROVED,
            approved_at=datetime.now(UTC),
            version=1,
        )
        database.add(request_record)
        database.flush()
        asset = RequestedAsset(
            request_id=request_record.id,
            openmetadata_entity_id="phase4-asset",
            entity_type="table",
            fully_qualified_name="service.db.schema.phase4_asset",
            display_name="Phase 4 asset",
            owner_snapshot_json={"items": []},
            domain_snapshot_json={"items": []},
            classification_snapshot_json=[],
            quality_snapshot_json={"status": "available"},
            requested_columns_json=["aggregate_metric"],
        )
        database.add(asset)
        database.flush()

        task = create_for_approved_request(database, request_record)
        database.commit()
        assert task.assignee_id == it_user.id

        active = update_task(
            database,
            task.id,
            ProvisioningTaskUpdate(
                version=task.version,
                status="IN_PROGRESS",
                delivery_method="SECURE_EXPORT",
                delivery_config={"masked": True},
            ),
            it_user,
            ActionContext("start"),
        )
        assert active.request_status == RequestStatus.PROVISIONING

        ready = complete_task(
            database,
            task.id,
            ProvisioningCompleteRequest(
                version=active.version,
                validation_result="Access verified",
                completion_evidence="Synthetic evidence reference",
            ),
            it_user,
            ActionContext("ready", "ready-1"),
        )
        assert ready.request_status == RequestStatus.READY_FOR_DELIVERY

        delivered = deliver_task(
            database,
            task.id,
            ProvisioningDeliverRequest(
                version=ready.task_version,
                delivery_location="Secure portal reference",
                completion_evidence="Synthetic delivery evidence",
            ),
            it_user,
            ActionContext("deliver", "deliver-1"),
        )
        assert delivered.request_status == RequestStatus.DELIVERED

        confirmed = confirm_receipt(
            database,
            request_record.id,
            delivered.request_version,
            requester,
            ActionContext("confirm", "confirm-1"),
        )
        assert confirmed.request_status == RequestStatus.IN_USE

        issue = create_issue(
            database,
            IssueCreate(
                request_id=request_record.id,
                requested_asset_id=asset.id,
                category="DEFINITION_UNCLEAR",
                severity="MEDIUM",
                title="Synthetic definition issue",
                description="The synthetic metric definition needs clarification",
                observed_at=datetime.now(UTC),
            ),
            requester,
            ActionContext("issue", "issue-1"),
        )
        assert issue.request_status == RequestStatus.ISSUE_REPORTED
        assert issue.assigned_steward_id == steward.id

        settings = Settings(
            app_secret_key="phase-four-test-secret",
            attachment_storage_path=str(tmp_path),
        )
        attachment = create_issue_attachment(
            database,
            issue.id,
            IssueAttachmentCreate(
                filename="evidence.txt",
                mime_type="text/plain",
                content_base64=base64.b64encode(b"synthetic evidence").decode(),
            ),
            requester,
            settings,
            ActionContext("attachment"),
        )
        query = attachment.download_url.split("?", 1)[1]
        values = dict(item.split("=", 1) for item in query.split("&"))
        path, stored = attachment_file(
            database,
            attachment.id,
            int(values["expires"]),
            values["signature"],
            requester,
            settings,
        )
        assert int(values["expires"]) > int(time.time())
        assert path.read_bytes() == b"synthetic evidence"
        assert stored.storage_key not in attachment.download_url

        investigating = update_issue(
            database,
            issue.id,
            IssueUpdate(
                version=issue.version,
                status="INVESTIGATING",
                assigned_steward_id=steward.id,
                priority="HIGH",
                investigation_notes="Reviewing the synthetic definition",
            ),
            steward,
            ActionContext("investigate"),
        )
        assert investigating.request_status == RequestStatus.INVESTIGATING
        assert investigating.priority == "HIGH"

        proposal = create_metadata_proposal(
            database,
            issue.id,
            MetadataProposalCreate(
                change_type="DESCRIPTION",
                current_value={"description": "Old synthetic description"},
                proposed_value={"description": "Clarified synthetic description"},
                justification="Resolve the reported definition gap",
            ),
            steward,
            ActionContext("proposal"),
        )
        assert proposal.status == "PROPOSED"

        resolved = resolve_issue(
            database,
            issue.id,
            IssueResolve(
                version=investigating.version,
                root_cause="Ambiguous synthetic description",
                resolution="Definition clarified in the proposal",
                metadata_update_required=True,
            ),
            steward,
            ActionContext("resolve", "resolve-1"),
        )
        assert resolved.status == "RESOLVED"
        assert resolved.request_status == RequestStatus.IN_USE
        assert database.scalar(select(Notification).where(Notification.user_id == requester.id))
        assert database.scalar(select(AuditEvent).where(AuditEvent.action == "DATA_DELIVERED"))
