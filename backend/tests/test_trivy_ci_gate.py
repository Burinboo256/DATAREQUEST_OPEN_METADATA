from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType


def _load_gate() -> ModuleType:
    script = Path(__file__).parents[2] / "scripts" / "trivy_ci_gate.py"
    spec = importlib.util.spec_from_file_location("trivy_ci_gate", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_collects_blocking_findings_without_secret_match() -> None:
    gate = _load_gate()
    report = {
        "Results": [
            {
                "Target": ".github/workflows/ci.yml",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-TEST",
                        "PkgName": "library",
                        "InstalledVersion": "1.0",
                        "FixedVersion": "1.1",
                        "Severity": "HIGH",
                    },
                    {"VulnerabilityID": "CVE-LOW", "Severity": "LOW"},
                ],
                "Misconfigurations": [
                    {
                        "ID": "AVD-TEST",
                        "Title": "Pinned action required",
                        "Message": "Use an immutable commit SHA.",
                        "Severity": "CRITICAL",
                        "CauseMetadata": {"StartLine": 12},
                    }
                ],
                "Secrets": [
                    {
                        "RuleID": "secret-test",
                        "Title": "Token",
                        "Severity": "HIGH",
                        "StartLine": 20,
                        "Match": "must-not-appear",
                    }
                ],
            }
        ]
    }

    findings = gate.collect_findings(report)

    assert len(findings) == 3
    assert findings[1]["line"] == 12
    assert "must-not-appear" not in repr(findings)
    assert findings[2]["message"] == (
        "Potential secret detected; inspect the restricted Trivy artifact. Match omitted."
    )


def test_main_returns_success_for_empty_report(tmp_path: Path, capsys: object) -> None:
    gate = _load_gate()
    report = tmp_path / "trivy.json"
    report.write_text('{"Results": []}', encoding="utf-8")

    assert gate.main([str(report)]) == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert captured.out == "Trivy blocking findings: 0\n"


def test_main_writes_only_sanitized_findings(tmp_path: Path) -> None:
    gate = _load_gate()
    report = tmp_path / "trivy.json"
    sanitized = tmp_path / "sanitized.json"
    report.write_text(
        '{"Results":[{"Target":"example.env","Secrets":[{'
        '"RuleID":"token","Title":"Token","Severity":"HIGH",'
        '"StartLine":2,"Match":"must-not-be-exported"}]}]}',
        encoding="utf-8",
    )

    assert gate.main(
        [str(report), "--sanitized-output", str(sanitized)]
    ) == 1
    exported = sanitized.read_text(encoding="utf-8")
    assert "must-not-be-exported" not in exported
    assert '"count": 1' in exported
