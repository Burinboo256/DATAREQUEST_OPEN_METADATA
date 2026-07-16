"""Turn Trivy JSON results into sanitized GitHub annotations and a CI exit code."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

BLOCKING_SEVERITIES = {"HIGH", "CRITICAL"}


def _workflow_escape(value: object, *, property_value: bool = False) -> str:
    escaped = str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if property_value:
        escaped = escaped.replace(":", "%3A").replace(",", "%2C")
    return escaped


def _line(value: object) -> int:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 1
    return max(parsed, 1)


def _finding(
    *, target: str, severity: str, identifier: str, title: str, message: str, line: int
) -> dict[str, object]:
    return {
        "target": target or ".",
        "severity": severity,
        "identifier": identifier or "TRIVY",
        "title": title or "Trivy finding",
        "message": message or "Review the Trivy result artifact.",
        "line": line,
    }


def collect_findings(report: dict[str, Any]) -> list[dict[str, object]]:
    """Collect only blocking findings without returning matched secret content."""
    findings: list[dict[str, object]] = []
    for result in report.get("Results") or []:
        target = str(result.get("Target") or ".")

        for item in result.get("Vulnerabilities") or []:
            severity = str(item.get("Severity") or "UNKNOWN").upper()
            if severity not in BLOCKING_SEVERITIES:
                continue
            package = str(item.get("PkgName") or "package")
            installed = str(item.get("InstalledVersion") or "unknown")
            fixed = str(item.get("FixedVersion") or "not available")
            findings.append(
                _finding(
                    target=target,
                    severity=severity,
                    identifier=str(item.get("VulnerabilityID") or "TRIVY-VULN"),
                    title=str(item.get("Title") or f"Vulnerable dependency: {package}"),
                    message=f"Package {package} {installed}; fixed version: {fixed}.",
                    line=1,
                )
            )

        for item in result.get("Misconfigurations") or []:
            severity = str(item.get("Severity") or "UNKNOWN").upper()
            if severity not in BLOCKING_SEVERITIES:
                continue
            cause = item.get("CauseMetadata") or {}
            findings.append(
                _finding(
                    target=target,
                    severity=severity,
                    identifier=str(item.get("ID") or item.get("AVDID") or "TRIVY-CONFIG"),
                    title=str(item.get("Title") or "Unsafe configuration"),
                    message=str(item.get("Message") or item.get("Description") or ""),
                    line=_line(cause.get("StartLine")),
                )
            )

        for item in result.get("Secrets") or []:
            severity = str(item.get("Severity") or "UNKNOWN").upper()
            if severity not in BLOCKING_SEVERITIES:
                continue
            findings.append(
                _finding(
                    target=target,
                    severity=severity,
                    identifier=str(item.get("RuleID") or "TRIVY-SECRET"),
                    title=str(item.get("Title") or "Potential secret"),
                    message=(
                        "Potential secret detected; inspect the restricted Trivy artifact. "
                        "Match omitted."
                    ),
                    line=_line(item.get("StartLine")),
                )
            )
    return findings


def emit_annotations(findings: list[dict[str, object]]) -> None:
    for finding in findings:
        properties = ",".join(
            (
                f"file={_workflow_escape(finding['target'], property_value=True)}",
                f"line={finding['line']}",
                "col=1",
                "title=" + _workflow_escape(
                    f"Trivy {finding['severity']} {finding['identifier']}", property_value=True
                ),
            )
        )
        message = _workflow_escape(f"{finding['title']}: {finding['message']}")
        print(f"::error {properties}::{message}")


def _write_sanitized_report(path: Path, findings: list[dict[str, object]]) -> None:
    payload = {"blocking_findings": findings, "count": len(findings)}
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    arguments = argv if argv is not None else sys.argv[1:]
    if len(arguments) not in {1, 3} or (
        len(arguments) == 3 and arguments[1] != "--sanitized-output"
    ):
        print(
            "usage: trivy_ci_gate.py <trivy-report.json> "
            "[--sanitized-output <output.json>]",
            file=sys.stderr,
        )
        return 2
    report_path = Path(arguments[0])
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Unable to read Trivy report: {exc}", file=sys.stderr)
        return 2
    findings = collect_findings(report)
    if len(arguments) == 3:
        try:
            _write_sanitized_report(Path(arguments[2]), findings)
        except OSError as exc:
            print(f"Unable to write sanitized Trivy report: {exc}", file=sys.stderr)
            return 2
    emit_annotations(findings)
    print(f"Trivy blocking findings: {len(findings)}")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
