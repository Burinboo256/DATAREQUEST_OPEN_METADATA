from pydantic import BaseModel


class DashboardMetric(BaseModel):
    key: str
    label: str
    value: float
    definition: str


class DashboardBreakdown(BaseModel):
    key: str
    count: int


class GovernanceMetrics(BaseModel):
    metrics: list[DashboardMetric]
    requests_by_status: list[DashboardBreakdown]
    issues_by_category: list[DashboardBreakdown]
    requests_by_department: list[DashboardBreakdown]
