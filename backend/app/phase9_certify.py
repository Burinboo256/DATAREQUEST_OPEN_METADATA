import argparse
import json
import os
from dataclasses import asdict, dataclass
from urllib.parse import urlparse

import httpx


class CertificationError(Exception):
    pass


@dataclass(frozen=True)
class CertificationCheck:
    name: str
    passed: bool
    detail: str


def certify(
    base_url: str,
    metrics_token: str,
    *,
    allow_http_localhost: bool = False,
    transport: httpx.BaseTransport | None = None,
) -> list[CertificationCheck]:
    normalized = base_url.strip().rstrip("/")
    parsed = urlparse(normalized)
    localhost_http = parsed.hostname in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (allow_http_localhost and localhost_http):
        raise CertificationError("Certification target must use HTTPS")
    if not metrics_token:
        raise CertificationError("SIDATAREQ_METRICS_TOKEN is required")

    checks: list[CertificationCheck] = []
    with httpx.Client(timeout=20, transport=transport) as client:
        application = client.get(f"{normalized}/api/health")
        checks.append(_status_check("application_health", application))
        expected_headers = {
            "x-content-type-options": "nosniff",
            "x-frame-options": "DENY",
            "cache-control": "no-store",
        }
        headers_ok = all(
            application.headers.get(name) == value
            for name, value in expected_headers.items()
        )
        checks.append(
            CertificationCheck(
                "security_headers",
                headers_ok,
                "required response headers present" if headers_ok else "required headers missing",
            )
        )
        if application.is_success:
            environment = application.json().get("environment")
            environment_ok = environment == "production" or allow_http_localhost
            checks.append(
                CertificationCheck(
                    "production_environment",
                    environment_ok,
                    "production environment reported"
                    if environment_ok
                    else "target is not production",
                )
            )

        database = client.get(f"{normalized}/api/health/database")
        checks.append(_json_value_check("database", database, "status", "ok"))
        openmetadata = client.get(f"{normalized}/api/health/openmetadata")
        checks.append(_json_value_check("openmetadata", openmetadata, "status", "ok"))
        if openmetadata.is_success:
            payload = openmetadata.json()
            boundary_ok = payload.get("mode") == "external" and payload.get("ssl") == "verified"
            checks.append(
                CertificationCheck(
                    "openmetadata_boundary",
                    boundary_ok,
                    "external read-only HTTPS boundary verified"
                    if boundary_ok
                    else "external verified-SSL boundary not reported",
                )
            )
        integrations = client.get(f"{normalized}/api/health/integrations")
        checks.append(_json_value_check("integrations", integrations, "status", "ok"))
        auth = client.get(f"{normalized}/api/auth/config")
        auth_ok = False
        if auth.is_success:
            payload = auth.json()
            auth_ok = not payload.get("mock_enabled") and bool(
                payload.get("oidc_enabled") or payload.get("local_enabled")
            )
        checks.append(
            CertificationCheck(
                "production_authentication",
                auth_ok,
                "real authentication enabled" if auth_ok else "real authentication not verified",
            )
        )
        metrics = client.get(
            f"{normalized}/api/health/metrics",
            headers={"Authorization": f"Bearer {metrics_token}"},
        )
        metrics_ok = metrics.is_success and "sidatareq_http_requests_total" in metrics.text
        checks.append(
            CertificationCheck(
                "monitoring_metrics",
                metrics_ok,
                "protected Prometheus metrics available" if metrics_ok else "metrics unavailable",
            )
        )
    return checks


def _status_check(name: str, response: httpx.Response) -> CertificationCheck:
    return CertificationCheck(
        name,
        response.is_success,
        f"HTTP {response.status_code}",
    )


def _json_value_check(
    name: str,
    response: httpx.Response,
    field: str,
    expected: str,
) -> CertificationCheck:
    actual = response.json().get(field) if response.is_success else None
    passed = response.is_success and actual == expected
    return CertificationCheck(name, passed, f"{field}={actual or 'unavailable'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run sanitized SiDataReq Phase 9 checks")
    parser.add_argument("base_url")
    parser.add_argument("--allow-http-localhost", action="store_true")
    arguments = parser.parse_args()
    token = os.environ.get("SIDATAREQ_METRICS_TOKEN", "")
    try:
        checks = certify(
            arguments.base_url,
            token,
            allow_http_localhost=arguments.allow_http_localhost,
        )
    except (CertificationError, httpx.HTTPError, ValueError) as exc:
        raise SystemExit(f"Phase 9 certification could not run: {exc}") from exc
    print(json.dumps([asdict(check) for check in checks], indent=2))
    if not all(check.passed for check in checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
