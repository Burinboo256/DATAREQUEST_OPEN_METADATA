import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models import (
    Approval,
    AuditEvent,
    DataIssue,
    DataRequest,
    Notification,
    ProvisioningTask,
    RequestedAsset,
    RiskRule,
    SlaPolicy,
    User,
    UserRoleAssignment,
    WorkflowRule,
)
from app.models.enums import RequestStatus, Role, RoleScopeType
from app.services.auth import MOCK_USERS
from app.services.policies import ensure_default_policy

NAMESPACE = uuid.UUID("9ab84a08-9ae5-49e5-ad17-df2fae4fc064")


def stable_id(value: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, value)


CATALOG_ASSETS = (
    ("table", "sidata.clinical.patient_encounter", "ตารางการรับบริการ"),
    ("table", "sidata.lab.laboratory_result", "ตารางผลตรวจทางห้องปฏิบัติการ"),
    ("table", "sidata.pharmacy.medication_order", "ตารางคำสั่งยา"),
    ("table", "sidata.master.patient_demographic", "ตารางข้อมูลประชากรผู้รับบริการ"),
    ("dashboard", "sidata.executive.hospital_overview", "แดชบอร์ดภาพรวมโรงพยาบาล"),
    ("dashboard", "sidata.pharmacy.antibiotic_usage", "แดชบอร์ดการใช้ยาปฏิชีวนะ"),
    ("table", "sidata.appointment.appointment", "ตารางนัดหมาย"),
    ("table", "sidata.finance.billing_summary", "ตารางสรุปการเรียกเก็บ"),
    ("table", "sidata.master.clinical_department", "มิติหน่วยงานคลินิก"),
    ("table", "sidata.master.drug", "ตารางข้อมูลยา"),
    ("pipeline", "sidata.pipeline.daily_encounter", "กระบวนการประมวลผลผู้รับบริการรายวัน"),
    ("table", "sidata.quality.readmission_metric", "ตัวชี้วัดการกลับมารักษาซ้ำ"),
    ("table", "sidata.hr.department_reference", "ข้อมูลอ้างอิงหน่วยงาน"),
    ("dashboard", "sidata.quality.waiting_time", "แดชบอร์ดระยะเวลารอคอย"),
    ("table", "sidata.finance.cost_center", "ตารางศูนย์ต้นทุน"),
    ("table", "sidata.inventory.medical_supply", "ตารางเวชภัณฑ์"),
    ("topic", "sidata.event.appointment_status", "เหตุการณ์สถานะนัดหมาย"),
    ("table", "sidata.research.study_registry", "ทะเบียนโครงการวิจัย"),
    ("dashboard", "sidata.operations.bed_occupancy", "แดชบอร์ดการใช้เตียง"),
    ("table", "sidata.master.calendar", "ตารางปฏิทินองค์กร"),
)


def build_users() -> list[User]:
    users = [
        User(
            id=user.id,
            external_id=f"mock:{user.email}",
            email=user.email,
            display_name=user.display_name,
            department=user.department,
            role=user.role,
        )
        for user in MOCK_USERS
    ]
    extra_roles = [
        Role.REQUESTER,
        Role.DATA_OWNER,
        Role.DATA_STEWARD,
        Role.IT_PROVISIONER,
        Role.REQUESTER,
    ]
    for index, role in enumerate(extra_roles, start=8):
        users.append(
            User(
                id=stable_id(f"user-{index}"),
                external_id=f"mock:user-{index}",
                email=f"user{index}@autogov.local",
                display_name=f"ผู้ใช้งานตัวอย่าง {index}",
                department="ฝ่ายข้อมูลตัวอย่าง",
                role=role,
            )
        )
    return users


def ensure_role_assignments(session: Session, users: list[User]) -> bool:
    existing_keys = set(
        session.execute(
            select(
                UserRoleAssignment.user_id,
                UserRoleAssignment.role,
                UserRoleAssignment.scope_type,
                UserRoleAssignment.scope_value,
            )
        ).all()
    )
    assignments = [
        UserRoleAssignment(
            user_id=user.id,
            role=user.role,
            scope_type=RoleScopeType.GLOBAL,
            scope_value="",
            source="SEED",
            active=True,
        )
        for user in users
        if (user.id, user.role, RoleScopeType.GLOBAL, "") not in existing_keys
    ]
    session.add_all(assignments)
    return bool(assignments)


def seed(session: Session) -> bool:
    existing_users = list(session.scalars(select(User)))
    if existing_users:
        changed = ensure_role_assignments(session, existing_users)
        changed = ensure_default_policy(session) or changed
        session.commit()
        return changed

    users = build_users()
    session.add_all(users)
    session.flush()
    ensure_role_assignments(session, users)

    statuses = list(RequestStatus)
    requests: list[DataRequest] = []
    assets: list[RequestedAsset] = []
    now = datetime.now(UTC)
    for index in range(15):
        status = statuses[index % 12]
        request = DataRequest(
            id=stable_id(f"request-{index}"),
            request_number=f"DR-2026-{index + 1:04d}",
            requester_id=users[index % len(users)].id,
            title=f"คำขอข้อมูลเพื่อการวิเคราะห์ตัวอย่าง {index + 1}",
            business_purpose="ใช้ข้อมูลสังเคราะห์เพื่อวางแผนและประเมินบริการภายในองค์กร",
            expected_outcome="รายงานสรุปเพื่อสนับสนุนการตัดสินใจ",
            project_name="โครงการพัฒนาคุณภาพข้อมูล",
            department=users[index % len(users)].department,
            usage_type="ANALYTICS",
            access_type="READ_ONLY",
            requested_start_date=date.today(),
            requested_end_date=date.today() + timedelta(days=90),
            retention_period_days=90,
            contains_personal_data=index % 4 == 0,
            external_sharing=False,
            estimated_volume="MEDIUM",
            urgency="NORMAL",
            status=status,
            risk_level="HIGH" if index % 4 == 0 else "LOW",
            risk_score=75.0 if index % 4 == 0 else 20.0,
            current_step=status.value,
        )
        requests.append(request)
        for offset in range(2 if index < 5 else 1):
            asset_index = (index + offset) % len(CATALOG_ASSETS)
            entity_type, fqn, name = CATALOG_ASSETS[asset_index]
            assets.append(
                RequestedAsset(
                    id=stable_id(f"asset-{index}-{offset}"),
                    request_id=request.id,
                    openmetadata_entity_id=str(stable_id(f"om-{fqn}")),
                    entity_type=entity_type,
                    fully_qualified_name=fqn,
                    display_name=name,
                    owner_snapshot_json={"name": "Data Owner ตัวอย่าง"},
                    domain_snapshot_json={"name": "ข้อมูลองค์กร"},
                    classification_snapshot_json=[{"tag": "Sensitive"}] if index % 4 == 0 else [],
                    quality_snapshot_json={"status": "Passed" if index % 3 else "Warning"},
                    requested_columns_json=["aggregate_metric"],
                    access_level="AGGREGATED",
                )
            )
    session.add_all(requests)
    session.flush()
    session.add_all(assets)
    session.flush()

    approvals = [
        Approval(
            id=stable_id(f"approval-{index}"),
            request_id=requests[index].id,
            approver_id=users[1].id,
            approval_type="DATA_OWNER",
            sequence=1,
            status="PENDING" if index % 2 else "DECIDED",
            decision=None if index % 2 else "APPROVED",
            comments="อนุมัติเฉพาะข้อมูลสรุป" if index % 2 == 0 else None,
            conditions_json={"aggregated_only": True},
        )
        for index in range(8)
    ]
    tasks = [
        ProvisioningTask(
            id=stable_id(f"task-{index}"),
            request_id=requests[index + 5].id,
            assignee_id=users[3].id,
            task_type="SECURE_EXPORT",
            status="IN_PROGRESS" if index % 2 else "TODO",
            delivery_method="SECURE_PORTAL",
            technical_conditions="ข้อมูลสรุปและไม่รวมตัวระบุ",
        )
        for index in range(5)
    ]
    issues = [
        DataIssue(
            id=stable_id(f"issue-{index}"),
            request_id=requests[index + 7].id,
            requested_asset_id=assets[index + 7].id,
            reporter_id=users[0].id,
            category="DEFINITION_UNCLEAR" if index % 2 else "OUTDATED_DATA",
            severity="MEDIUM",
            title=f"ปัญหาข้อมูลตัวอย่าง {index + 1}",
            description="คำอธิบายปัญหาจากข้อมูลสังเคราะห์ ไม่มีข้อมูลบุคคลจริง",
            status="OPEN",
            assigned_steward_id=users[2].id,
        )
        for index in range(6)
    ]
    notifications = [
        Notification(
            id=stable_id(f"notification-{index}"),
            user_id=users[index % len(users)].id,
            request_id=requests[index % len(requests)].id,
            type="REQUEST_STATUS",
            title="สถานะคำขอมีการเปลี่ยนแปลง",
            message="ตรวจสอบสถานะล่าสุดได้ในระบบ SiDataReq",
        )
        for index in range(10)
    ]
    audits = [
        AuditEvent(
            id=stable_id(f"audit-{index}"),
            request_id=requests[index % len(requests)].id,
            actor_id=users[index % len(users)].id,
            action="SEED_EVENT",
            entity_type="DataRequest",
            entity_id=str(requests[index % len(requests)].id),
            previous_value_json={},
            new_value_json={"sequence": index + 1},
            correlation_id=str(stable_id(f"correlation-{index}")),
            created_at=now - timedelta(minutes=100 - index),
        )
        for index in range(100)
    ]
    session.add_all(approvals)
    session.add_all(tasks)
    session.add_all(issues)
    session.add_all(notifications)
    session.add_all(audits)
    session.add_all(
        [
            WorkflowRule(
                name="คำขอข้อมูลอ่อนไหว",
                priority=10,
                condition_json={"contains_personal_data": True},
                action_json={"add_reviewer": "SECURITY_REVIEWER"},
                active=True,
            ),
            RiskRule(
                code="SENSITIVE_DATA",
                name="ข้อมูลอ่อนไหว",
                description="เพิ่มคะแนนเมื่อคำขอเกี่ยวข้องกับข้อมูลอ่อนไหว",
                condition_json={"tag": "Sensitive"},
                score=40,
                severity="HIGH",
                active=True,
            ),
            SlaPolicy(
                name="คำขอความเสี่ยงสูง",
                request_type="DATA_ACCESS",
                risk_level="HIGH",
                review_hours=72,
                provisioning_hours=120,
                active=True,
            ),
        ]
    )
    session.commit()
    ensure_default_policy(session)
    return True


def main() -> None:
    with SessionLocal() as session:
        created = seed(session)
    print("Seed data created." if created else "Seed data already exists; no changes made.")


if __name__ == "__main__":
    main()
