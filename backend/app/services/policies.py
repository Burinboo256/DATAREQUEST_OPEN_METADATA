import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql import Select

from app.models import (
    DataRequest,
    PolicyRiskRule,
    PolicyVersion,
    PolicyWorkflowRule,
)
from app.schemas.auth import AuthUser
from app.schemas.policies import (
    ApprovalPolicyStepInput,
    PolicyCondition,
    PolicyDraftCreate,
    PolicyDraftUpdate,
    PolicySimulationResponse,
    PolicyVersionListResponse,
    PolicyVersionSummary,
    PolicyVersionView,
    RiskPolicyRuleInput,
    WorkflowPolicyRuleInput,
)
from app.services.audit import record_audit
from app.services.risk import (
    assess_risk_with_policy,
    default_policy_risk_rules,
    default_policy_workflow_rules,
)


class PolicyNotFoundError(Exception):
    pass


class PolicyConflictError(Exception):
    pass


class PolicyValidationError(Exception):
    pass


def list_policy_versions(database: Session) -> PolicyVersionListResponse:
    records = list(
        database.scalars(
            _policy_query().order_by(PolicyVersion.version.desc())
        ).unique()
    )
    active = next((record.id for record in records if record.status == "PUBLISHED"), None)
    return PolicyVersionListResponse(
        items=[_summary(record) for record in records], active_version_id=active
    )


def get_policy_version(database: Session, policy_id: uuid.UUID) -> PolicyVersionView:
    return _view(_get_policy(database, policy_id))


def create_policy_draft(
    database: Session,
    payload: PolicyDraftCreate,
    actor: AuthUser,
    correlation_id: str,
) -> PolicyVersionView:
    source = None
    if payload.based_on_id is not None:
        source = _get_policy(database, payload.based_on_id)
    else:
        source = database.scalar(
            _policy_query()
            .where(PolicyVersion.status == "PUBLISHED")
            .order_by(PolicyVersion.version.desc())
        )
    record = _new_policy_record(
        database,
        title=payload.title,
        description=payload.description,
        actor_id=actor.id,
        source=source,
    )
    record_audit(
        database,
        request_id=None,
        actor_id=actor.id,
        action="POLICY_DRAFT_CREATED",
        entity_type="PolicyVersion",
        entity_id=str(record.id),
        correlation_id=correlation_id,
        new={
            "version": record.version,
            "based_on_id": str(record.based_on_id) if record.based_on_id else None,
        },
    )
    database.commit()
    return get_policy_version(database, record.id)


def update_policy_draft(
    database: Session,
    policy_id: uuid.UUID,
    payload: PolicyDraftUpdate,
    actor: AuthUser,
    correlation_id: str,
) -> PolicyVersionView:
    record = _get_policy(database, policy_id)
    _require_editable(record, payload.lock_version)
    previous: dict[str, object] = {
        "lock_version": record.lock_version,
        "risk_rule_count": len(record.risk_rules),
        "workflow_rule_count": len(record.workflow_rules),
    }
    record.title = payload.title
    record.description = payload.description
    record.risk_rules.clear()
    record.workflow_rules.clear()
    database.flush()
    record.risk_rules.extend(_risk_records(payload.risk_rules))
    record.workflow_rules.extend(_workflow_records(payload.workflow_rules))
    record.lock_version += 1
    record_audit(
        database,
        request_id=None,
        actor_id=actor.id,
        action="POLICY_DRAFT_UPDATED",
        entity_type="PolicyVersion",
        entity_id=str(record.id),
        correlation_id=correlation_id,
        previous=previous,
        new={
            "lock_version": record.lock_version,
            "risk_rule_count": len(payload.risk_rules),
            "workflow_rule_count": len(payload.workflow_rules),
        },
    )
    database.commit()
    return get_policy_version(database, record.id)


def publish_policy(
    database: Session,
    policy_id: uuid.UUID,
    lock_version: int,
    actor: AuthUser,
    correlation_id: str,
) -> PolicyVersionView:
    record = _get_policy(database, policy_id, for_update=True)
    _require_editable(record, lock_version)
    _validate_publishable(record)
    now = datetime.now(UTC)
    active = database.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.status == "PUBLISHED", PolicyVersion.id != record.id)
        .with_for_update()
    )
    if active is not None:
        active.status = "RETIRED"
        active.retired_at = now
        active.lock_version += 1
        database.flush()
    record.status = "PUBLISHED"
    record.published_by_id = actor.id
    record.published_at = now
    record.retired_at = None
    record.lock_version += 1
    record_audit(
        database,
        request_id=None,
        actor_id=actor.id,
        action="POLICY_PUBLISHED",
        entity_type="PolicyVersion",
        entity_id=str(record.id),
        correlation_id=correlation_id,
        previous={"status": "DRAFT", "lock_version": lock_version},
        new={
            "status": "PUBLISHED",
            "version": record.version,
            "replaced_policy_id": str(active.id) if active else None,
        },
    )
    database.commit()
    return get_policy_version(database, record.id)


def rollback_policy(
    database: Session,
    policy_id: uuid.UUID,
    actor: AuthUser,
    correlation_id: str,
) -> PolicyVersionView:
    target = _get_policy(database, policy_id)
    if target.status == "DRAFT":
        raise PolicyValidationError("A draft cannot be used as a rollback target")
    record = _new_policy_record(
        database,
        title=f"Rollback to policy v{target.version}",
        description=f"Published rollback copy of policy version {target.version}.",
        actor_id=actor.id,
        source=target,
    )
    _validate_publishable(record)
    now = datetime.now(UTC)
    active = database.scalar(
        select(PolicyVersion)
        .where(PolicyVersion.status == "PUBLISHED", PolicyVersion.id != record.id)
        .with_for_update()
    )
    if active is not None:
        active.status = "RETIRED"
        active.retired_at = now
        active.lock_version += 1
        database.flush()
    record.status = "PUBLISHED"
    record.published_by_id = actor.id
    record.published_at = now
    record.lock_version += 1
    record_audit(
        database,
        request_id=None,
        actor_id=actor.id,
        action="POLICY_ROLLED_BACK",
        entity_type="PolicyVersion",
        entity_id=str(record.id),
        correlation_id=correlation_id,
        previous={"source_policy_id": str(target.id), "source_version": target.version},
        new={
            "status": "PUBLISHED",
            "version": record.version,
            "replaced_policy_id": str(active.id) if active else None,
        },
    )
    database.commit()
    return get_policy_version(database, record.id)


def simulate_policy(
    database: Session, policy_id: uuid.UUID, request_id: uuid.UUID
) -> PolicySimulationResponse:
    policy = _get_policy(database, policy_id)
    request_record = database.scalar(
        select(DataRequest)
        .options(selectinload(DataRequest.assets))
        .where(DataRequest.id == request_id)
    )
    if request_record is None:
        raise PolicyNotFoundError("Request not found")
    assessment = assess_risk_with_policy(database, request_record, policy)
    return PolicySimulationResponse(
        policy_version_id=policy.id,
        policy_version_number=policy.version,
        request_id=request_record.id,
        score=assessment.score,
        level=assessment.level,
        reasons=[reason.model_dump() for reason in assessment.reasons],
        approval_route=[step.model_dump() for step in assessment.approval_route],
        estimated_review_hours=assessment.estimated_review_hours,
    )


def ensure_default_policy(database: Session) -> bool:
    if database.scalar(select(PolicyVersion.id).limit(1)) is not None:
        return False
    record = _new_policy_record(
        database,
        title="Default governance policy",
        description="Baseline risk and sequential approval policy.",
        actor_id=None,
        source=None,
    )
    record.status = "PUBLISHED"
    record.published_at = datetime.now(UTC)
    record.lock_version += 1
    database.commit()
    return True


def _new_policy_record(
    database: Session,
    *,
    title: str,
    description: str,
    actor_id: uuid.UUID | None,
    source: PolicyVersion | None,
) -> PolicyVersion:
    latest_version = database.scalar(
        select(PolicyVersion.version)
        .order_by(PolicyVersion.version.desc())
        .limit(1)
        .with_for_update()
    )
    next_version = int(latest_version or 0) + 1
    record = PolicyVersion(
        version=next_version,
        status="DRAFT",
        title=title,
        description=description,
        based_on_id=source.id if source else None,
        created_by_id=actor_id,
        lock_version=1,
    )
    if source is None:
        record.risk_rules.extend(_risk_records(default_policy_risk_rules()))
        record.workflow_rules.extend(_workflow_records(default_policy_workflow_rules()))
    else:
        record.risk_rules.extend(
            PolicyRiskRule(
                code=rule.code,
                name=rule.name,
                description=rule.description,
                priority=rule.priority,
                condition_json=rule.condition_json,
                score=rule.score,
                severity=rule.severity,
                enabled=rule.enabled,
            )
            for rule in source.risk_rules
        )
        record.workflow_rules.extend(
            PolicyWorkflowRule(
                code=rule.code,
                name=rule.name,
                description=rule.description,
                priority=rule.priority,
                condition_json=rule.condition_json,
                steps_json=rule.steps_json,
                enabled=rule.enabled,
            )
            for rule in source.workflow_rules
        )
    database.add(record)
    database.flush()
    return record


def _risk_records(rules: list[RiskPolicyRuleInput]) -> list[PolicyRiskRule]:
    return [
        PolicyRiskRule(
            code=rule.code,
            name=rule.name,
            description=rule.description,
            priority=rule.priority,
            condition_json=rule.condition.model_dump(),
            score=rule.score,
            severity=rule.severity,
            enabled=rule.enabled,
        )
        for rule in rules
    ]


def _workflow_records(rules: list[WorkflowPolicyRuleInput]) -> list[PolicyWorkflowRule]:
    return [
        PolicyWorkflowRule(
            code=rule.code,
            name=rule.name,
            description=rule.description,
            priority=rule.priority,
            condition_json=rule.condition.model_dump(),
            steps_json=[step.model_dump() for step in rule.steps],
            enabled=rule.enabled,
        )
        for rule in rules
    ]


def _validate_publishable(record: PolicyVersion) -> None:
    if not any(rule.enabled for rule in record.risk_rules):
        raise PolicyValidationError("At least one risk rule must be enabled")
    enabled_workflows = [rule for rule in record.workflow_rules if rule.enabled]
    if not enabled_workflows:
        raise PolicyValidationError("At least one workflow rule must be enabled")
    has_owner_baseline = False
    for rule in enabled_workflows:
        condition = rule.condition_json
        predicates = condition.get("predicates", [])
        is_always = condition.get("match") == "ALL" and any(
            isinstance(predicate, dict)
            and predicate.get("field") == "always"
            and predicate.get("operator", "eq") == "eq"
            and predicate.get("value") is True
            for predicate in predicates
        )
        has_owner = any(
            step.get("approval_type") == "DATA_OWNER" for step in rule.steps_json
        )
        has_owner_baseline = has_owner_baseline or (is_always and has_owner)
    if not has_owner_baseline:
        raise PolicyValidationError(
            "An enabled always-match DATA_OWNER workflow rule is required"
        )


def _require_editable(record: PolicyVersion, lock_version: int) -> None:
    if record.status != "DRAFT":
        raise PolicyConflictError("Published and retired policy versions are immutable")
    if record.lock_version != lock_version:
        raise PolicyConflictError("Policy draft was changed by another session")


def _get_policy(
    database: Session, policy_id: uuid.UUID, *, for_update: bool = False
) -> PolicyVersion:
    query = _policy_query().where(PolicyVersion.id == policy_id)
    if for_update:
        query = query.with_for_update()
    record = database.scalar(query)
    if record is None:
        raise PolicyNotFoundError("Policy version not found")
    return record


def _policy_query() -> Select[tuple[PolicyVersion]]:
    return select(PolicyVersion).options(
        selectinload(PolicyVersion.risk_rules),
        selectinload(PolicyVersion.workflow_rules),
    )


def _summary(record: PolicyVersion) -> PolicyVersionSummary:
    return PolicyVersionSummary(
        id=record.id,
        version=record.version,
        status=record.status,  # type: ignore[arg-type]
        title=record.title,
        description=record.description,
        based_on_id=record.based_on_id,
        lock_version=record.lock_version,
        risk_rule_count=len(record.risk_rules),
        workflow_rule_count=len(record.workflow_rules),
        created_by_id=record.created_by_id,
        published_by_id=record.published_by_id,
        created_at=record.created_at,
        updated_at=record.updated_at,
        published_at=record.published_at,
        retired_at=record.retired_at,
    )


def _view(record: PolicyVersion) -> PolicyVersionView:
    summary = _summary(record)
    return PolicyVersionView(
        **summary.model_dump(),
        risk_rules=[
            RiskPolicyRuleInput(
                code=rule.code,
                name=rule.name,
                description=rule.description,
                priority=rule.priority,
                condition=PolicyCondition.model_validate(rule.condition_json),
                score=rule.score,
                severity=rule.severity,  # type: ignore[arg-type]
                enabled=rule.enabled,
            )
            for rule in sorted(record.risk_rules, key=lambda item: (item.priority, item.code))
        ],
        workflow_rules=[
            WorkflowPolicyRuleInput(
                code=rule.code,
                name=rule.name,
                description=rule.description,
                priority=rule.priority,
                condition=PolicyCondition.model_validate(rule.condition_json),
                steps=[
                    ApprovalPolicyStepInput.model_validate(step) for step in rule.steps_json
                ],
                enabled=rule.enabled,
            )
            for rule in sorted(
                record.workflow_rules, key=lambda item: (item.priority, item.code)
            )
        ],
    )
