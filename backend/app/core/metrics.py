from __future__ import annotations

import threading
from collections import Counter


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class MetricsRegistry:
    """Small in-process Prometheus registry with bounded labels.

    Phase 13 can replace this with a shared telemetry backend. Route labels must be
    FastAPI templates, never raw paths containing request or entity identifiers.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._http_requests: Counter[tuple[str, str, int]] = Counter()
        self._http_duration_sum: dict[tuple[str, str], float] = {}
        self._http_duration_count: Counter[tuple[str, str]] = Counter()
        self._integration_up: dict[str, int] = {}
        self._failures: Counter[str] = Counter()

    def observe_http(self, method: str, route: str, status: int, duration_seconds: float) -> None:
        key = (method.upper(), route, status)
        duration_key = (method.upper(), route)
        with self._lock:
            self._http_requests[key] += 1
            self._http_duration_sum[duration_key] = (
                self._http_duration_sum.get(duration_key, 0.0) + duration_seconds
            )
            self._http_duration_count[duration_key] += 1

    def set_integration(self, component: str, available: bool) -> None:
        with self._lock:
            self._integration_up[component] = int(available)

    def increment_failure(self, component: str) -> None:
        with self._lock:
            self._failures[component] += 1

    def render(self) -> str:
        with self._lock:
            requests = dict(self._http_requests)
            duration_sum = dict(self._http_duration_sum)
            duration_count = dict(self._http_duration_count)
            integrations = dict(self._integration_up)
            failures = dict(self._failures)

        lines = [
            "# HELP sidatareq_http_requests_total HTTP requests by route template and status.",
            "# TYPE sidatareq_http_requests_total counter",
        ]
        for (method, route, status), request_count in sorted(requests.items()):
            labels = (
                f'method="{_escape_label(method)}",route="{_escape_label(route)}",'
                f'status="{status}"'
            )
            lines.append(f"sidatareq_http_requests_total{{{labels}}} {request_count}")
        lines.extend(
            [
                "# HELP sidatareq_http_request_duration_seconds_sum Total request duration.",
                "# TYPE sidatareq_http_request_duration_seconds_sum counter",
                "# HELP sidatareq_http_request_duration_seconds_count Observed request count.",
                "# TYPE sidatareq_http_request_duration_seconds_count counter",
            ]
        )
        for (method, route), duration_total in sorted(duration_sum.items()):
            labels = f'method="{_escape_label(method)}",route="{_escape_label(route)}"'
            lines.append(
                f"sidatareq_http_request_duration_seconds_sum{{{labels}}} {duration_total:.6f}"
            )
            lines.append(
                "sidatareq_http_request_duration_seconds_count"
                f"{{{labels}}} {duration_count[(method, route)]}"
            )
        lines.extend(
            [
                "# HELP sidatareq_integration_up Last integration probe result.",
                "# TYPE sidatareq_integration_up gauge",
            ]
        )
        for component, integration_value in sorted(integrations.items()):
            lines.append(
                "sidatareq_integration_up"
                f'{{component="{_escape_label(component)}"}} {integration_value}'
            )
        lines.extend(
            [
                "# HELP sidatareq_integration_failures_total Integration operation failures.",
                "# TYPE sidatareq_integration_failures_total counter",
            ]
        )
        for component, failure_count in sorted(failures.items()):
            lines.append(
                "sidatareq_integration_failures_total"
                f'{{component="{_escape_label(component)}"}} {failure_count}'
            )
        return "\n".join(lines) + "\n"


metrics = MetricsRegistry()
