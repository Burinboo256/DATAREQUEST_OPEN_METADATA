"""Validate sanitized evidence required to close Phase 9."""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

DEPENDENCIES = (
    "tls",
    "openmetadata",
    "authentication",
    "malware_scanner",
    "smtp",
    "secret_manager",
    "backup",
    "monitoring",
)
OUTAGES = ("openmetadata", "authentication", "smtp", "malware_scanner", "postgresql")
SIGNOFFS = ("security", "data_governance", "operations", "application_owner")
FORBIDDEN_SECRET_KEYS = {
    "api_key",
    "api_token",
    "client_secret",
    "password",
    "private_key",
    "secret_value",
    "token",
}
PLACEHOLDER_WORDS = {"pending", "required", "tbd", "todo", "unassigned"}


def _mapping(value: object, path: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        errors.append(f"{path}: must be an object")
        return {}
    return value


def _text(value: object, path: str, errors: list[str]) -> str:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{path}: must be a non-empty string")
        return ""
    text = value.strip()
    if text.lower() in PLACEHOLDER_WORDS or text.startswith("<"):
        errors.append(f"{path}: placeholder values are not accepted")
    return text


def _https(value: object, path: str, errors: list[str]) -> None:
    text = _text(value, path, errors)
    if not text:
        return
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        errors.append(f"{path}: must be an absolute HTTPS URL")


def _timestamp(value: object, path: str, errors: list[str]) -> None:
    text = _text(value, path, errors)
    if not text:
        return
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{path}: must be an ISO 8601 timestamp")
        return
    if parsed.tzinfo is None:
        errors.append(f"{path}: must include a timezone")


def _passed(record: dict[str, Any], path: str, errors: list[str]) -> None:
    if record.get("status") != "passed":
        errors.append(f"{path}.status: must be 'passed'")
    _https(record.get("evidence_url"), f"{path}.evidence_url", errors)


def _positive_number(value: object, path: str, errors: list[str]) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        errors.append(f"{path}: must be a non-negative number")
        return None
    return float(value)


def _find_forbidden_keys(value: object, path: str, errors: list[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{path}.{key}" if path else str(key)
            if str(key).lower() in FORBIDDEN_SECRET_KEYS:
                errors.append(f"{child_path}: secret material is forbidden in evidence")
            _find_forbidden_keys(child, child_path, errors)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _find_forbidden_keys(child, f"{path}[{index}]", errors)


def validate(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    _find_forbidden_keys(record, "", errors)
    if record.get("schema_version") != 1:
        errors.append("schema_version: must be 1")

    release = _mapping(record.get("release"), "release", errors)
    sha = _text(release.get("git_sha"), "release.git_sha", errors)
    if sha and not re.fullmatch(r"[0-9a-f]{40}", sha):
        errors.append("release.git_sha: must be a full lowercase 40-character commit SHA")
    for image in ("backend_image_digest", "frontend_image_digest"):
        digest = _text(release.get(image), f"release.{image}", errors)
        if digest and not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            errors.append(f"release.{image}: must be a sha256 image digest")
    _https(release.get("ci_run_url"), "release.ci_run_url", errors)
    _https(release.get("acceptance_base_url"), "release.acceptance_base_url", errors)
    _text(release.get("environment_id"), "release.environment_id", errors)
    _timestamp(release.get("completed_at"), "release.completed_at", errors)

    dependencies = _mapping(record.get("dependencies"), "dependencies", errors)
    for name in DEPENDENCIES:
        path = f"dependencies.{name}"
        item = _mapping(dependencies.get(name), path, errors)
        _text(item.get("owner"), f"{path}.owner", errors)
        _text(item.get("acceptance_environment"), f"{path}.acceptance_environment", errors)
        _passed(item, path, errors)

    certification = _mapping(record.get("certification"), "certification", errors)
    _passed(certification, "certification", errors)
    _timestamp(certification.get("executed_at"), "certification.executed_at", errors)

    browser = _mapping(record.get("browser_smoke"), "browser_smoke", errors)
    _passed(browser, "browser_smoke", errors)
    for viewport in ("desktop_passed", "mobile_passed"):
        if browser.get(viewport) is not True:
            errors.append(f"browser_smoke.{viewport}: must be true")

    drills = _mapping(record.get("drills"), "drills", errors)
    restore = _mapping(drills.get("backup_restore"), "drills.backup_restore", errors)
    _passed(restore, "drills.backup_restore", errors)
    approved_rpo = _positive_number(
        restore.get("approved_rpo_minutes"),
        "drills.backup_restore.approved_rpo_minutes",
        errors,
    )
    observed_rpo = _positive_number(
        restore.get("observed_rpo_minutes"),
        "drills.backup_restore.observed_rpo_minutes",
        errors,
    )
    approved_rto = _positive_number(
        restore.get("approved_rto_minutes"),
        "drills.backup_restore.approved_rto_minutes",
        errors,
    )
    observed_rto = _positive_number(
        restore.get("observed_rto_minutes"),
        "drills.backup_restore.observed_rto_minutes",
        errors,
    )
    if approved_rpo is not None and observed_rpo is not None and observed_rpo > approved_rpo:
        errors.append("drills.backup_restore: observed RPO exceeds the approved target")
    if approved_rto is not None and observed_rto is not None and observed_rto > approved_rto:
        errors.append("drills.backup_restore: observed RTO exceeds the approved target")

    rollback = _mapping(drills.get("rollback"), "drills.rollback", errors)
    _passed(rollback, "drills.rollback", errors)
    outages = _mapping(drills.get("outages"), "drills.outages", errors)
    for name in OUTAGES:
        path = f"drills.outages.{name}"
        outage = _mapping(outages.get(name), path, errors)
        _passed(outage, path, errors)
        for field in ("alert_observed", "recovered"):
            if outage.get(field) is not True:
                errors.append(f"{path}.{field}: must be true")

    signoffs = _mapping(record.get("signoffs"), "signoffs", errors)
    for role in SIGNOFFS:
        path = f"signoffs.{role}"
        signoff = _mapping(signoffs.get(role), path, errors)
        _text(signoff.get("approver_reference"), f"{path}.approver_reference", errors)
        if signoff.get("decision") != "approved":
            errors.append(f"{path}.decision: must be 'approved'")
        _timestamp(signoff.get("signed_at"), f"{path}.signed_at", errors)
        _https(signoff.get("evidence_url"), f"{path}.evidence_url", errors)
    return errors


def main(argv: list[str] | None = None) -> int:
    arguments = argv if argv is not None else sys.argv[1:]
    if len(arguments) != 1:
        print("usage: phase9_acceptance_gate.py <acceptance-record.json>", file=sys.stderr)
        return 2
    try:
        payload = json.loads(Path(arguments[0]).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Unable to read acceptance record: {exc}", file=sys.stderr)
        return 2
    if not isinstance(payload, dict):
        print("Acceptance record must be a JSON object.", file=sys.stderr)
        return 2
    errors = validate(payload)
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"Phase 9 acceptance: FAILED ({len(errors)} issue(s))")
        return 1
    print("Phase 9 acceptance: PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
