from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

PolicyStatus = Literal["DRAFT", "PUBLISHED", "RETIRED"]
PolicyField = Literal[
    "always",
    "contains_personal_data",
    "external_sharing",
    "restricted_data",
    "confidential_data",
    "sensitive_tag",
    "missing_owner",
    "missing_description",
    "quality_warning",
    "cross_domain",
    "large_volume",
    "direct_production_access",
    "long_retention",
    "identifier_columns",
    "wildcard_columns",
    "usage_type",
    "access_type",
    "retention_period_days",
    "urgency",
    "estimated_volume",
    "department",
    "risk_level",
    "risk_score",
]
PolicyOperator = Literal["eq", "neq", "gt", "gte", "lt", "lte", "in", "contains"]
PolicyValue = str | int | float | bool | list[str | int | float | bool]
ApprovalType = Literal["DATA_OWNER", "DATA_STEWARD", "SECURITY_REVIEWER"]


class PolicyPredicate(BaseModel):
    field: PolicyField
    operator: PolicyOperator = "eq"
    value: PolicyValue

    @model_validator(mode="after")
    def validate_operator_value(self) -> "PolicyPredicate":
        if self.operator == "in" and not isinstance(self.value, list):
            raise ValueError("The in operator requires a list value")
        if self.operator in {"gt", "gte", "lt", "lte"} and (
            isinstance(self.value, bool) or not isinstance(self.value, (int, float))
        ):
            raise ValueError("Comparison operators require a numeric value")
        if self.operator == "contains" and not isinstance(self.value, str):
            raise ValueError("The contains operator requires a string value")
        return self


class PolicyCondition(BaseModel):
    match: Literal["ALL", "ANY"] = "ALL"
    predicates: Annotated[list[PolicyPredicate], Field(min_length=1, max_length=20)]


class RiskPolicyRuleInput(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[A-Z][A-Z0-9_]*$")
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=2000)
    priority: int = Field(ge=1, le=10000)
    condition: PolicyCondition
    score: float = Field(ge=0, le=100)
    severity: Literal["LOW", "MEDIUM", "HIGH"]
    enabled: bool = True


class ApprovalPolicyStepInput(BaseModel):
    approval_type: ApprovalType
    label: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=1000)


class WorkflowPolicyRuleInput(BaseModel):
    code: str = Field(min_length=2, max_length=80, pattern=r"^[A-Z][A-Z0-9_]*$")
    name: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1, max_length=2000)
    priority: int = Field(ge=1, le=10000)
    condition: PolicyCondition
    steps: Annotated[list[ApprovalPolicyStepInput], Field(min_length=1, max_length=3)]
    enabled: bool = True

    @model_validator(mode="after")
    def unique_steps(self) -> "WorkflowPolicyRuleInput":
        roles = [step.approval_type for step in self.steps]
        if len(roles) != len(set(roles)):
            raise ValueError("Approval roles cannot repeat within a workflow rule")
        return self


class PolicyDraftCreate(BaseModel):
    title: str = Field(default="Policy draft", min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    based_on_id: UUID | None = None


class PolicyDraftUpdate(BaseModel):
    lock_version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    risk_rules: Annotated[list[RiskPolicyRuleInput], Field(min_length=1, max_length=100)]
    workflow_rules: Annotated[
        list[WorkflowPolicyRuleInput], Field(min_length=1, max_length=50)
    ]

    @model_validator(mode="after")
    def unique_codes_and_priorities(self) -> "PolicyDraftUpdate":
        for label, rules in (
            ("risk", self.risk_rules),
            ("workflow", self.workflow_rules),
        ):
            codes = [rule.code for rule in rules]
            priorities = [rule.priority for rule in rules]
            if len(codes) != len(set(codes)):
                raise ValueError(f"Duplicate {label} rule code")
            if len(priorities) != len(set(priorities)):
                raise ValueError(f"Duplicate {label} rule priority")
        return self


class PolicyPublishRequest(BaseModel):
    lock_version: int = Field(ge=1)


class PolicySimulationRequest(BaseModel):
    request_id: UUID


class PolicyVersionSummary(BaseModel):
    id: UUID
    version: int
    status: PolicyStatus
    title: str
    description: str
    based_on_id: UUID | None
    lock_version: int
    risk_rule_count: int
    workflow_rule_count: int
    created_by_id: UUID | None
    published_by_id: UUID | None
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None
    retired_at: datetime | None


class PolicyVersionListResponse(BaseModel):
    items: list[PolicyVersionSummary]
    active_version_id: UUID | None


class PolicyVersionView(PolicyVersionSummary):
    risk_rules: list[RiskPolicyRuleInput]
    workflow_rules: list[WorkflowPolicyRuleInput]


class PolicySimulationResponse(BaseModel):
    policy_version_id: UUID
    policy_version_number: int
    request_id: UUID
    score: float
    level: Literal["LOW", "MEDIUM", "HIGH"]
    reasons: list[dict[str, object]]
    approval_route: list[dict[str, object]]
    estimated_review_hours: int
