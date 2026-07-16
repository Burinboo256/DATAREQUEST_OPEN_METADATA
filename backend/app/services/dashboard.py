from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import DataIssue, DataRequest
from app.schemas.dashboard import DashboardBreakdown, DashboardMetric, GovernanceMetrics


def governance_metrics(database: Session) -> GovernanceMetrics:
    requests = list(
        database.scalars(
            select(DataRequest).options(selectinload(DataRequest.assets))
        )
    )
    issues = list(database.scalars(select(DataIssue)))
    status_counts = Counter(record.status.value for record in requests)
    department_counts = Counter(record.department for record in requests)
    issue_counts = Counter(record.category for record in issues)
    approval_hours = [
        (record.approved_at - record.submitted_at).total_seconds() / 3600
        for record in requests
        if record.approved_at and record.submitted_at
    ]
    provisioning_hours = [
        (record.delivered_at - record.approved_at).total_seconds() / 3600
        for record in requests
        if record.delivered_at and record.approved_at
    ]
    decided = status_counts.get("APPROVED", 0) + status_counts.get("REJECTED", 0)
    approved = status_counts.get("APPROVED", 0)
    high_risk = sum(record.risk_level == "HIGH" for record in requests)
    sensitive = sum(record.contains_personal_data for record in requests)
    missing_owner = sum(
        not asset.owner_snapshot_json or not asset.owner_snapshot_json.get("items")
        for record in requests
        for asset in record.assets
    )
    missing_description = sum(
        not asset.description_snapshot for record in requests for asset in record.assets
    )
    return GovernanceMetrics(
        metrics=[
            _metric("total_requests", "Total requests", len(requests), "All stored requests."),
            _metric(
                "average_approval_hours",
                "Average approval hours",
                _average(approval_hours),
                "Mean elapsed hours from submission to final approval.",
            ),
            _metric(
                "average_provisioning_hours",
                "Average provisioning hours",
                _average(provisioning_hours),
                "Mean elapsed hours from approval to delivery.",
            ),
            _metric(
                "approval_rate",
                "Approval rate",
                round((approved / decided * 100) if decided else 0, 2),
                "Approved requests divided by approved plus rejected requests.",
            ),
            _metric("high_risk", "High-risk requests", high_risk, "Requests rated HIGH."),
            _metric(
                "sensitive_requests",
                "Sensitive requests",
                sensitive,
                "Requests explicitly marked as containing personal data.",
            ),
            _metric(
                "open_issues",
                "Open issues",
                sum(issue.status != "RESOLVED" for issue in issues),
                "Issues not yet resolved.",
            ),
            _metric(
                "missing_owners",
                "Assets missing owners",
                missing_owner,
                "Requested asset snapshots without an owner.",
            ),
            _metric(
                "missing_descriptions",
                "Assets missing descriptions",
                missing_description,
                "Requested asset snapshots without a description.",
            ),
        ],
        requests_by_status=_breakdown(status_counts),
        issues_by_category=_breakdown(issue_counts),
        requests_by_department=_breakdown(department_counts),
    )


def _metric(key: str, label: str, value: float, definition: str) -> DashboardMetric:
    return DashboardMetric(key=key, label=label, value=float(value), definition=definition)


def _average(values: list[float]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def _breakdown(counts: Counter[str]) -> list[DashboardBreakdown]:
    return [
        DashboardBreakdown(key=key, count=count)
        for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
