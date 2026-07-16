from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any


def _load_gate() -> ModuleType:
    script = Path(__file__).parents[2] / "scripts" / "phase9_acceptance_gate.py"
    spec = importlib.util.spec_from_file_location("phase9_acceptance_gate", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _evidence(status: str = "passed") -> dict[str, object]:
    return {"status": status, "evidence_url": "https://evidence.example.org/item/1"}


def _valid_record() -> dict[str, Any]:
    dependencies = {
        name: {
            **_evidence(),
            "owner": f"team-{name}",
            "acceptance_environment": "production-acceptance",
        }
        for name in (
            "tls",
            "openmetadata",
            "authentication",
            "malware_scanner",
            "smtp",
            "secret_manager",
            "backup",
            "monitoring",
        )
    }
    outages = {
        name: {**_evidence(), "alert_observed": True, "recovered": True}
        for name in (
            "openmetadata",
            "authentication",
            "smtp",
            "malware_scanner",
            "postgresql",
        )
    }
    signoffs = {
        role: {
            "approver_reference": f"approval-{role}",
            "decision": "approved",
            "signed_at": "2026-07-16T12:00:00+07:00",
            "evidence_url": "https://evidence.example.org/approval/1",
        }
        for role in ("security", "data_governance", "operations", "application_owner")
    }
    return {
        "schema_version": 1,
        "release": {
            "git_sha": "a" * 40,
            "backend_image_digest": "sha256:" + "b" * 64,
            "frontend_image_digest": "sha256:" + "c" * 64,
            "ci_run_url": "https://github.com/example/project/actions/runs/1",
            "acceptance_base_url": "https://sidatareq.example.org",
            "environment_id": "production-acceptance",
            "completed_at": "2026-07-16T12:00:00+07:00",
        },
        "dependencies": dependencies,
        "certification": {
            **_evidence(),
            "executed_at": "2026-07-16T10:00:00Z",
        },
        "browser_smoke": {
            **_evidence(),
            "desktop_passed": True,
            "mobile_passed": True,
        },
        "drills": {
            "backup_restore": {
                **_evidence(),
                "approved_rpo_minutes": 15,
                "observed_rpo_minutes": 5,
                "approved_rto_minutes": 60,
                "observed_rto_minutes": 25,
            },
            "rollback": _evidence(),
            "outages": outages,
        },
        "signoffs": signoffs,
    }


def test_acceptance_gate_accepts_complete_sanitized_evidence() -> None:
    gate = _load_gate()

    assert gate.validate(_valid_record()) == []


def test_acceptance_gate_rejects_placeholders_secrets_and_failed_targets() -> None:
    gate = _load_gate()
    record = _valid_record()
    record["api_token"] = None
    record["dependencies"]["tls"]["owner"] = "UNASSIGNED"
    restore = record["drills"]["backup_restore"]
    restore["observed_rto_minutes"] = 61

    errors = gate.validate(record)

    assert any("secret material is forbidden" in error for error in errors)
    assert any("placeholder values" in error for error in errors)
    assert any("observed RTO exceeds" in error for error in errors)
