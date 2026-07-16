from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DataRequest, PolicyVersion, RiskRule, SlaPolicy
from app.schemas.policies import (
    ApprovalPolicyStepInput,
    PolicyCondition,
    PolicyPredicate,
    RiskPolicyRuleInput,
    WorkflowPolicyRuleInput,
)
from app.schemas.workflow import ApprovalRouteStep, RiskAssessment, RiskLevel, RiskReason


@dataclass(frozen=True)
class RuleDefinition:
    code: str
    name: str
    description: str
    condition: dict[str, object]
    score: float
    severity: str


DEFAULT_RULES = (
    RuleDefinition(
        "PERSONAL_DATA",
        "Personal data requested",
        "The request explicitly includes personal data.",
        {"signal": "contains_personal_data"},
        30,
        "HIGH",
    ),
    RuleDefinition(
        "EXTERNAL_SHARING",
        "External sharing",
        "Data will be shared with a party outside the organization.",
        {"signal": "external_sharing"},
        30,
        "HIGH",
    ),
    RuleDefinition(
        "RESTRICTED_DATA",
        "Restricted classification",
        "At least one selected asset is classified as restricted.",
        {"signal": "restricted_data"},
        40,
        "HIGH",
    ),
    RuleDefinition(
        "CONFIDENTIAL_DATA",
        "Confidential classification",
        "At least one selected asset is classified as confidential.",
        {"signal": "confidential_data"},
        20,
        "MEDIUM",
    ),
    RuleDefinition(
        "SENSITIVE_DATA",
        "Sensitive metadata tag",
        "At least one selected asset has a sensitive or PII tag.",
        {"signal": "sensitive_tag"},
        30,
        "HIGH",
    ),
    RuleDefinition(
        "MISSING_OWNER",
        "Missing data owner",
        "At least one selected asset has no owner in its metadata snapshot.",
        {"signal": "missing_owner"},
        15,
        "MEDIUM",
    ),
    RuleDefinition(
        "MISSING_DESCRIPTION",
        "Missing description",
        "At least one selected asset has no metadata description.",
        {"signal": "missing_description"},
        5,
        "LOW",
    ),
    RuleDefinition(
        "QUALITY_WARNING",
        "Data quality warning",
        "Quality is unavailable, not verified, or reports a warning.",
        {"signal": "quality_warning"},
        5,
        "MEDIUM",
    ),
    RuleDefinition(
        "CROSS_DOMAIN",
        "Cross-domain request",
        "Selected assets span more than one data domain.",
        {"signal": "cross_domain"},
        15,
        "MEDIUM",
    ),
    RuleDefinition(
        "LARGE_VOLUME",
        "Large data volume",
        "The expected data volume is large.",
        {"signal": "large_volume"},
        15,
        "MEDIUM",
    ),
    RuleDefinition(
        "DIRECT_PRODUCTION_ACCESS",
        "Direct production access",
        "The requested access method indicates direct production access.",
        {"signal": "direct_production_access"},
        25,
        "HIGH",
    ),
    RuleDefinition(
        "LONG_RETENTION",
        "Long retention period",
        "The requested retention period is longer than one year.",
        {"signal": "long_retention"},
        10,
        "MEDIUM",
    ),
    RuleDefinition(
        "IDENTIFIER_COLUMNS",
        "Identifier columns requested",
        "Requested columns appear to contain direct identifiers.",
        {"signal": "identifier_columns"},
        15,
        "HIGH",
    ),
    RuleDefinition(
        "WILDCARD_COLUMNS",
        "Broad column selection",
        "No explicit column restriction was provided for at least one table.",
        {"signal": "wildcard_columns"},
        10,
        "MEDIUM",
    ),
)


def default_risk_rule_records() -> list[RiskRule]:
    return [
        RiskRule(
            code=rule.code,
            name=rule.name,
            description=rule.description,
            condition_json=rule.condition,
            score=rule.score,
            severity=rule.severity,
            active=True,
        )
        for rule in DEFAULT_RULES
    ]


def assess_risk(database: Session, request_record: DataRequest) -> RiskAssessment:
    policy = database.scalar(
        select(PolicyVersion)
        .options(
            selectinload(PolicyVersion.risk_rules),
            selectinload(PolicyVersion.workflow_rules),
        )
        .where(PolicyVersion.status == "PUBLISHED")
        .order_by(PolicyVersion.version.desc())
    )
    if policy is not None:
        return assess_risk_with_policy(database, request_record, policy)
    return _assess_legacy_risk(database, request_record)


def assess_risk_with_policy(
    database: Session, request_record: DataRequest, policy: PolicyVersion
) -> RiskAssessment:
    signals = _signals(request_record)
    context = _policy_context(request_record, signals)
    reasons = []
    for rule in sorted(policy.risk_rules, key=lambda item: (item.priority, item.code)):
        if not rule.enabled or not _matches_policy_condition(rule.condition_json, context):
            continue
        reasons.append(
            RiskReason(
                code=rule.code,
                name=rule.name,
                description=rule.description,
                score=rule.score,
                severity=rule.severity,
            )
        )
    score = min(100.0, 10.0 + sum(reason.score for reason in reasons))
    level: RiskLevel = "HIGH" if score >= 60 else "MEDIUM" if score >= 30 else "LOW"
    context.update({"risk_level": level, "risk_score": score})
    route = _policy_approval_route(policy, context)
    return RiskAssessment(
        score=score,
        level=level,
        reasons=reasons,
        approval_route=route,
        estimated_review_hours=_review_hours(database, level),
        policy_version_id=policy.id,
        policy_version_number=policy.version,
    )


def default_policy_risk_rules() -> list[RiskPolicyRuleInput]:
    return [
        RiskPolicyRuleInput(
            code=rule.code,
            name=rule.name,
            description=rule.description,
            priority=index * 10,
            condition=PolicyCondition(
                match="ALL",
                predicates=[PolicyPredicate(field=rule.condition["signal"], value=True)],  # type: ignore[arg-type]
            ),
            score=rule.score,
            severity=rule.severity,  # type: ignore[arg-type]
            enabled=True,
        )
        for index, rule in enumerate(DEFAULT_RULES, start=1)
    ]


def default_policy_workflow_rules() -> list[WorkflowPolicyRuleInput]:
    return [
        WorkflowPolicyRuleInput(
            code="BASE_OWNER_REVIEW",
            name="Data owner review",
            description="Every data request requires business ownership review.",
            priority=10,
            condition=PolicyCondition(
                match="ALL",
                predicates=[PolicyPredicate(field="always", value=True)],
            ),
            steps=[
                ApprovalPolicyStepInput(
                    approval_type="DATA_OWNER",
                    label="Data Owner",
                    reason="Business ownership review is required for every data request.",
                )
            ],
        ),
        WorkflowPolicyRuleInput(
            code="GOVERNANCE_METADATA_REVIEW",
            name="Metadata governance review",
            description="Metadata quality and cross-domain concerns require steward review.",
            priority=20,
            condition=PolicyCondition(
                match="ANY",
                predicates=[
                    PolicyPredicate(field="missing_owner", value=True),
                    PolicyPredicate(field="quality_warning", value=True),
                    PolicyPredicate(field="cross_domain", value=True),
                    PolicyPredicate(field="missing_description", value=True),
                ],
            ),
            steps=[
                ApprovalPolicyStepInput(
                    approval_type="DATA_STEWARD",
                    label="Data Steward",
                    reason="Metadata quality or cross-domain governance review is required.",
                )
            ],
        ),
        WorkflowPolicyRuleInput(
            code="SECURITY_RISK_REVIEW",
            name="Security review",
            description="High-risk or sensitive use requires security review.",
            priority=30,
            condition=PolicyCondition(
                match="ANY",
                predicates=[
                    PolicyPredicate(field="risk_level", value="HIGH"),
                    PolicyPredicate(field="contains_personal_data", value=True),
                    PolicyPredicate(field="external_sharing", value=True),
                    PolicyPredicate(field="restricted_data", value=True),
                    PolicyPredicate(field="confidential_data", value=True),
                    PolicyPredicate(field="sensitive_tag", value=True),
                ],
            ),
            steps=[
                ApprovalPolicyStepInput(
                    approval_type="SECURITY_REVIEWER",
                    label="Security Reviewer",
                    reason="Sensitive, high-risk, or external use requires security review.",
                )
            ],
        ),
    ]


def _assess_legacy_risk(database: Session, request_record: DataRequest) -> RiskAssessment:
    signals = _signals(request_record)
    configured = {rule.code: rule for rule in database.scalars(select(RiskRule))}
    definitions: list[RuleDefinition] = []
    default_codes = {item.code for item in DEFAULT_RULES}
    for default in DEFAULT_RULES:
        stored = configured.get(default.code)
        if stored is None:
            definitions.append(default)
        elif stored.active:
            definitions.append(_definition(stored))
    definitions.extend(
        _definition(rule)
        for code, rule in configured.items()
        if code not in default_codes and rule.active
    )

    reasons = [
        RiskReason(
            code=rule.code,
            name=rule.name,
            description=rule.description,
            score=rule.score,
            severity=rule.severity,
        )
        for rule in definitions
        if _matches(rule.condition, signals, request_record)
    ]
    score = min(100.0, 10.0 + sum(reason.score for reason in reasons))
    level: RiskLevel = "HIGH" if score >= 60 else "MEDIUM" if score >= 30 else "LOW"
    route = _approval_route(level, signals)
    review_hours = _review_hours(database, level)
    return RiskAssessment(
        score=score,
        level=level,
        reasons=reasons,
        approval_route=route,
        estimated_review_hours=review_hours,
    )


def _policy_context(
    request_record: DataRequest, signals: dict[str, bool]
) -> dict[str, object]:
    return {
        "always": True,
        **signals,
        "usage_type": request_record.usage_type or "",
        "access_type": request_record.access_type or "",
        "retention_period_days": request_record.retention_period_days or 0,
        "urgency": request_record.urgency,
        "estimated_volume": request_record.estimated_volume or "",
        "department": request_record.department,
    }


def _matches_policy_condition(
    condition_json: dict[str, object], context: dict[str, object]
) -> bool:
    condition = PolicyCondition.model_validate(condition_json)
    results = [_matches_predicate(predicate, context) for predicate in condition.predicates]
    return all(results) if condition.match == "ALL" else any(results)


def _matches_predicate(predicate: PolicyPredicate, context: dict[str, object]) -> bool:
    actual = context.get(predicate.field)
    expected = predicate.value
    if predicate.operator == "eq":
        return actual == expected
    if predicate.operator == "neq":
        return actual != expected
    if predicate.operator == "in":
        return isinstance(expected, list) and actual in expected
    if predicate.operator == "contains":
        if isinstance(actual, str) and isinstance(expected, str):
            return expected.lower() in actual.lower()
        if isinstance(actual, list):
            return expected in actual
        return False
    if (
        isinstance(actual, (int, float))
        and not isinstance(actual, bool)
        and isinstance(expected, (int, float))
        and not isinstance(expected, bool)
    ):
        if predicate.operator == "gt":
            return actual > expected
        if predicate.operator == "gte":
            return actual >= expected
        if predicate.operator == "lt":
            return actual < expected
        if predicate.operator == "lte":
            return actual <= expected
    return False


def _policy_approval_route(
    policy: PolicyVersion, context: dict[str, object]
) -> list[ApprovalRouteStep]:
    steps: list[ApprovalRouteStep] = []
    included: set[str] = set()
    for rule in sorted(policy.workflow_rules, key=lambda item: (item.priority, item.code)):
        if not rule.enabled or not _matches_policy_condition(rule.condition_json, context):
            continue
        for raw_step in rule.steps_json:
            step = ApprovalPolicyStepInput.model_validate(raw_step)
            if step.approval_type in included:
                continue
            included.add(step.approval_type)
            steps.append(
                ApprovalRouteStep(
                    sequence=len(steps) + 1,
                    approval_type=step.approval_type,
                    label=step.label,
                    reason=step.reason,
                )
            )
    return steps


def _definition(rule: RiskRule) -> RuleDefinition:
    return RuleDefinition(
        code=rule.code,
        name=rule.name,
        description=rule.description,
        condition=rule.condition_json,
        score=rule.score,
        severity=rule.severity,
    )


def _asset_items(value: dict[str, object]) -> list[object]:
    items = value.get("items")
    if isinstance(items, list):
        return items
    return [value] if value else []


def _signals(request_record: DataRequest) -> dict[str, bool]:
    tag_values: list[str] = []
    domain_values: set[str] = set()
    columns: list[str] = []
    missing_owner = False
    missing_description = False
    quality_warning = False
    wildcard_columns = False
    for asset in request_record.assets:
        tag_values.extend(
            str(value).lower()
            for tag in asset.classification_snapshot_json
            for value in tag.values()
        )
        for domain in _asset_items(asset.domain_snapshot_json):
            domain_values.add(str(domain).lower())
        missing_owner = missing_owner or not _asset_items(asset.owner_snapshot_json)
        missing_description = missing_description or not bool(asset.description_snapshot)
        quality_text = str(asset.quality_snapshot_json).lower()
        quality_warning = quality_warning or any(
            value in quality_text for value in ("warning", "failed", "unavailable", "not_verified")
        )
        columns.extend(column.lower() for column in asset.requested_columns_json)
        wildcard_columns = wildcard_columns or (
            asset.entity_type == "table" and not asset.requested_columns_json
        )
    tags = " ".join(tag_values)
    access = (request_record.access_type or "").lower()
    return {
        "contains_personal_data": request_record.contains_personal_data,
        "external_sharing": request_record.external_sharing,
        "restricted_data": "restricted" in tags,
        "confidential_data": "confidential" in tags,
        "sensitive_tag": any(value in tags for value in ("sensitive", "pii", "personal")),
        "missing_owner": missing_owner,
        "missing_description": missing_description,
        "quality_warning": quality_warning,
        "cross_domain": len(domain_values) > 1,
        "large_volume": (request_record.estimated_volume or "").upper() == "LARGE",
        "direct_production_access": "production" in access or "direct" in access,
        "long_retention": bool(
            request_record.retention_period_days and request_record.retention_period_days > 365
        ),
        "identifier_columns": any(
            token in column
            for column in columns
            for token in ("patient_id", "citizen_id", "email", "phone", "identifier")
        ),
        "wildcard_columns": wildcard_columns,
    }


def _matches(
    condition: dict[str, object], signals: dict[str, bool], request_record: DataRequest
) -> bool:
    signal = condition.get("signal")
    if isinstance(signal, str):
        return signals.get(signal, False)
    tag = condition.get("tag")
    if isinstance(tag, str):
        return tag.lower() in " ".join(
            str(value).lower()
            for asset in request_record.assets
            for item in asset.classification_snapshot_json
            for value in item.values()
        )
    field = condition.get("field")
    if not isinstance(field, str) or not hasattr(request_record, field):
        return False
    actual = getattr(request_record, field)
    operator = condition.get("operator", "eq")
    expected = condition.get("value")
    if operator == "eq":
        return bool(actual == expected)
    if operator == "gt" and isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
        return bool(actual > expected)
    if operator == "in" and isinstance(expected, list):
        return bool(actual in expected)
    return False


def _approval_route(level: str, signals: dict[str, bool]) -> list[ApprovalRouteStep]:
    steps = [
        ApprovalRouteStep(
            sequence=1,
            approval_type="DATA_OWNER",
            label="Data Owner",
            reason="Business ownership review is required for every data request.",
        )
    ]
    if any(
        signals[key]
        for key in ("missing_owner", "quality_warning", "cross_domain", "missing_description")
    ):
        steps.append(
            ApprovalRouteStep(
                sequence=len(steps) + 1,
                approval_type="DATA_STEWARD",
                label="Data Steward",
                reason="Metadata quality or cross-domain governance review is required.",
            )
        )
    if level == "HIGH" or any(
        signals[key]
        for key in (
            "contains_personal_data",
            "external_sharing",
            "restricted_data",
            "confidential_data",
            "sensitive_tag",
        )
    ):
        steps.append(
            ApprovalRouteStep(
                sequence=len(steps) + 1,
                approval_type="SECURITY_REVIEWER",
                label="Security Reviewer",
                reason="Sensitive, high-risk, or external use requires security review.",
            )
        )
    return steps


def _review_hours(database: Session, level: str) -> int:
    policy = database.scalar(
        select(SlaPolicy)
        .where(SlaPolicy.active.is_(True), SlaPolicy.risk_level == level)
        .order_by(SlaPolicy.review_hours)
    )
    return policy.review_hours if policy else {"LOW": 24, "MEDIUM": 48, "HIGH": 72}[level]
