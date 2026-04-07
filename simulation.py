"""
Simulation environment for the IR agent.

Defines a service topology and pluggable Scenario objects. Both query_logs
and check_graph are scenario-aware so the agent has realistic, internally
consistent data to work with.
"""

import random
from dataclasses import dataclass, field
from typing import Optional

# ---------------------------------------------------------------------------
# Topology
# ---------------------------------------------------------------------------

SERVICES = [
    "billing-service",
    "billing-db",
    "payment-gateway",
    "auth-service",
    "api-gateway",
    "notification-service",
]

# Human-readable dependency description (used to seed context graph hints)
TOPOLOGY_EDGES = [
    ("billing-service",      "billing-db",          "depends_on"),
    ("billing-service",      "payment-gateway",      "depends_on"),
    ("billing-service",      "auth-service",         "depends_on"),
    ("api-gateway",          "billing-service",      "routes_to"),
    ("api-gateway",          "auth-service",         "routes_to"),
    ("billing-service",      "notification-service", "publishes_to"),
]


# ---------------------------------------------------------------------------
# Scenario definition
# ---------------------------------------------------------------------------

@dataclass
class LogEntry:
    timestamp: str
    level: str
    service: str
    message: str

    def __str__(self):
        return f"{self.level} {self.timestamp} [{self.service}] {self.message}"


@dataclass
class MetricAnomaly:
    """How a given graph looks relative to normal."""
    correlation: float   # correlation with alerting metric (0-1)
    stddev: float        # stddevs from the alerting metric baseline


@dataclass
class DeploymentEvent:
    timestamp: str
    service: str
    version: str
    deployed_by: str
    notes: str

    def __str__(self):
        return f"{self.timestamp}  {self.service}  {self.version}  by {self.deployed_by}  — {self.notes}"


@dataclass
class Scenario:
    name: str
    description: str
    root_cause: str

    # service -> list of log lines visible when that service is queried
    logs: dict[str, list[LogEntry]] = field(default_factory=dict)

    # graph_name -> MetricAnomaly (rest are near-zero noise)
    anomalous_graphs: dict[str, MetricAnomaly] = field(default_factory=dict)

    # Red-herring graphs that look slightly elevated but are unrelated
    red_herrings: dict[str, MetricAnomaly] = field(default_factory=dict)

    # Recent deployment events (last 24h)
    deployments: list[DeploymentEvent] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Pre-built scenarios
# ---------------------------------------------------------------------------

_DB_DEPLOYMENTS = [
    DeploymentEvent("2026-04-05 09:12", "auth-service",    "v2.4.1", "ci-bot",    "Routine dependency bump"),
    DeploymentEvent("2026-04-05 11:30", "billing-service", "v3.1.0", "ci-bot",    "No schema changes"),
    DeploymentEvent("2026-04-04 16:45", "billing-db",      "v5.2.3", "dba-team",  "Postgres minor version upgrade (no config change)"),
    # NOTE: the reporting job is a scheduled cron — not a deployment — so it won't appear here
]

_GATEWAY_DEPLOYMENTS = [
    DeploymentEvent("2026-04-05 10:00", "payment-gateway", "v1.9.2", "ci-bot",    "Retry logic tweak — no breaking changes"),
    DeploymentEvent("2026-04-05 08:00", "billing-service", "v3.0.9", "ci-bot",    "Minor logging fix"),
    DeploymentEvent("2026-04-04 14:00", "auth-service",    "v2.4.0", "ci-bot",    "Token refresh optimization"),
]

DB_CONNECTION_EXHAUSTION = Scenario(
    name="db_connection_exhaustion",
    description="billing-db connection pool is exhausted causing billing-service 500s",
    root_cause=(
        "billing-db connection pool exhausted (max_connections=100 hit). "
        "Root trigger: a long-running analytics query from the reporting job "
        "started at 15:55 holding 60 connections open, starving billing-service."
    ),
    logs={
        "billing-service": [
            LogEntry("2026-04-05 15:58:01", "WARN",  "billing-service", "Slow response from billing-db (1200ms)"),
            LogEntry("2026-04-05 15:59:44", "ERROR", "billing-service", "Database connection timeout after 3 retries"),
            LogEntry("2026-04-05 16:00:02", "ERROR", "billing-service", "Database connection timeout after 3 retries"),
            LogEntry("2026-04-05 16:00:15", "ERROR", "billing-service", "500 Internal Server Error – failed to process payment"),
            LogEntry("2026-04-05 16:01:23", "ERROR", "billing-service", "Database connection timeout after 3 retries"),
            LogEntry("2026-04-05 16:02:01", "ERROR", "billing-service", "Database connection timeout after 3 retries"),
            LogEntry("2026-04-05 16:03:10", "ERROR", "billing-service", "Circuit breaker OPEN for billing-db"),
        ],
        "billing-db": [
            LogEntry("2026-04-05 15:55:00", "INFO",  "billing-db", "Reporting job started: full table scan on transactions"),
            LogEntry("2026-04-05 15:57:30", "WARN",  "billing-db", "Active connections: 82/100"),
            LogEntry("2026-04-05 15:59:00", "WARN",  "billing-db", "Active connections: 97/100"),
            LogEntry("2026-04-05 15:59:50", "ERROR", "billing-db", "Max connections reached (100/100), rejecting new connections"),
            LogEntry("2026-04-05 16:00:05", "ERROR", "billing-db", "Max connections reached (100/100), rejecting new connections"),
            LogEntry("2026-04-05 16:02:00", "ERROR", "billing-db", "Slow query detected (45s): SELECT * FROM transactions WHERE ..."),
        ],
        "payment-gateway": [
            LogEntry("2026-04-05 16:00:30", "WARN",  "payment-gateway", "Increased timeout rate from billing-service (12%)"),
            LogEntry("2026-04-05 16:01:00", "WARN",  "payment-gateway", "Increased timeout rate from billing-service (28%)"),
        ],
        "auth-service": [
            LogEntry("2026-04-05 16:00:00", "INFO",  "auth-service", "Normal operation. No anomalies."),
        ],
        "api-gateway": [
            LogEntry("2026-04-05 16:00:10", "ERROR", "api-gateway", "Upstream billing-service returning 500 (rate: 34%)"),
            LogEntry("2026-04-05 16:01:30", "ERROR", "api-gateway", "Upstream billing-service returning 500 (rate: 61%)"),
        ],
        "notification-service": [
            LogEntry("2026-04-05 16:00:00", "INFO",  "notification-service", "Normal operation. No anomalies."),
        ],
    },
    anomalous_graphs={
        "billing-service.error_rate":        MetricAnomaly(correlation=0.97, stddev=8.2),
        "billing-db.active_connections":     MetricAnomaly(correlation=0.95, stddev=7.8),
        "billing-db.query_latency_p99":      MetricAnomaly(correlation=0.89, stddev=6.1),
        "billing-service.response_latency":  MetricAnomaly(correlation=0.88, stddev=5.9),
        "payment-gateway.timeout_rate":      MetricAnomaly(correlation=0.72, stddev=3.4),
        "api-gateway.5xx_rate":              MetricAnomaly(correlation=0.94, stddev=7.1),
    },
    red_herrings={
        "auth-service.error_rate":           MetricAnomaly(correlation=0.31, stddev=1.1),
        "notification-service.queue_depth":  MetricAnomaly(correlation=0.18, stddev=0.7),
    },
    deployments=_DB_DEPLOYMENTS,
)

PAYMENT_GATEWAY_OUTAGE = Scenario(
    name="payment_gateway_outage",
    description="Third-party payment gateway returning 503s, cascading into billing-service",
    root_cause=(
        "payment-gateway vendor experiencing partial outage. "
        "Their /charge endpoint returning 503 for ~40% of requests since 15:58. "
        "billing-service has no circuit breaker on payment-gateway calls."
    ),
    logs={
        "billing-service": [
            LogEntry("2026-04-05 15:58:30", "WARN",  "billing-service", "payment-gateway /charge returned 503"),
            LogEntry("2026-04-05 15:59:10", "ERROR", "billing-service", "payment-gateway /charge returned 503 (retry 1/3)"),
            LogEntry("2026-04-05 15:59:40", "ERROR", "billing-service", "payment-gateway /charge returned 503 (retry 2/3)"),
            LogEntry("2026-04-05 16:00:00", "ERROR", "billing-service", "payment-gateway /charge failed all retries – returning 500 to client"),
            LogEntry("2026-04-05 16:01:20", "ERROR", "billing-service", "500 Internal Server Error – payment processing failed"),
            LogEntry("2026-04-05 16:02:05", "ERROR", "billing-service", "500 Internal Server Error – payment processing failed"),
        ],
        "payment-gateway": [
            LogEntry("2026-04-05 15:57:50", "ERROR", "payment-gateway", "Upstream vendor API latency spike (p99: 8200ms)"),
            LogEntry("2026-04-05 15:58:20", "ERROR", "payment-gateway", "Vendor /charge endpoint: 503 Service Unavailable"),
            LogEntry("2026-04-05 16:00:00", "ERROR", "payment-gateway", "Vendor /charge endpoint: 503 Service Unavailable (partial outage confirmed)"),
        ],
        "billing-db": [
            LogEntry("2026-04-05 16:00:00", "INFO",  "billing-db", "Normal operation. Active connections: 23/100."),
        ],
        "auth-service": [
            LogEntry("2026-04-05 16:00:00", "INFO",  "auth-service", "Normal operation. No anomalies."),
        ],
        "api-gateway": [
            LogEntry("2026-04-05 16:00:15", "ERROR", "api-gateway", "Upstream billing-service returning 500 (rate: 38%)"),
        ],
        "notification-service": [
            LogEntry("2026-04-05 16:00:00", "INFO",  "notification-service", "Normal operation. No anomalies."),
        ],
    },
    anomalous_graphs={
        "billing-service.error_rate":        MetricAnomaly(correlation=0.95, stddev=7.9),
        "payment-gateway.error_rate":        MetricAnomaly(correlation=0.96, stddev=8.4),
        "payment-gateway.latency_p99":       MetricAnomaly(correlation=0.91, stddev=6.8),
        "api-gateway.5xx_rate":              MetricAnomaly(correlation=0.93, stddev=7.0),
    },
    red_herrings={
        "billing-db.active_connections":     MetricAnomaly(correlation=0.22, stddev=0.9),
        "auth-service.error_rate":           MetricAnomaly(correlation=0.15, stddev=0.6),
    },
    deployments=_GATEWAY_DEPLOYMENTS,
)

SCENARIOS = {
    s.name: s for s in [DB_CONNECTION_EXHAUSTION, PAYMENT_GATEWAY_OUTAGE]
}

# ---------------------------------------------------------------------------
# Active scenario (swap to change what the agent sees)
# ---------------------------------------------------------------------------

_active_scenario: Scenario = DB_CONNECTION_EXHAUSTION


def set_scenario(name: str):
    global _active_scenario
    if name not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {name}. Available: {list(SCENARIOS)}")
    _active_scenario = SCENARIOS[name]


def get_active_scenario() -> Scenario:
    return _active_scenario


# ---------------------------------------------------------------------------
# Query interface (used by tools)
# ---------------------------------------------------------------------------

def query_logs(service: str, start_time: str, end_time: str, filter_query: str = "") -> str:
    """Return log lines for a service, optionally filtered."""
    scenario = _active_scenario
    service_key = service.lower().strip()

    # Try exact match then fuzzy prefix match
    entries = scenario.logs.get(service_key)
    if entries is None:
        for key in scenario.logs:
            if key in service_key or service_key in key:
                entries = scenario.logs[key]
                break

    if not entries:
        return f"No logs found for '{service}' in the given time range."

    all_lines = [str(e) for e in entries]

    if not filter_query:
        return "\n".join(all_lines)

    filtered = [l for l in all_lines if filter_query.lower() in l.lower()]
    if not filtered:
        return (
            f"No logs matching '{filter_query}' for '{service}'. "
            f"({len(all_lines)} total entries exist — query without a filter to see all.)"
        )

    hidden = len(all_lines) - len(filtered)
    result = "\n".join(filtered)
    if hidden > 0:
        result += (
            f"\n[{hidden} additional entr{'ies' if hidden != 1 else 'y'} hidden by filter "
            f"'{filter_query}' — query without a filter to see full log.]"
        )
    return result


def _fuzzy_match(key: str, lookup: dict) -> str | None:
    """Return the best matching key from lookup, or None."""
    # Exact match
    if key in lookup:
        return key
    # Normalise separators and try again
    normalised = key.replace("_", "-").replace(" ", "-")
    if normalised in lookup:
        return normalised
    # Substring: both directions
    for k in lookup:
        kn = k.replace("_", "-")
        if kn in normalised or normalised in kn:
            return k
    return None


def _anomaly_status(stddev: float) -> str:
    if stddev >= 5.0:  return "CRITICAL"
    if stddev >= 2.0:  return "ELEVATED"
    return "NORMAL"


def _anomaly_note(graph: str, stddev: float, correlation: float) -> str:
    status = _anomaly_status(stddev)
    if status == "CRITICAL":
        return (
            f"{stddev:.1f} standard deviations above baseline — "
            f"strong correlation ({correlation:.2f}) with the alert trigger. "
            f"This metric was clearly anomalous at incident time."
        )
    if status == "ELEVATED":
        return (
            f"{stddev:.1f} stddevs above baseline — moderately elevated. "
            f"Correlation with alert: {correlation:.2f}. Investigate further."
        )
    return (
        f"Within normal range ({stddev:.1f} stddevs). "
        f"Low correlation with alert ({correlation:.2f}). Likely not related."
    )


def check_graph(graph_name: str, start_time: str, end_time: str) -> dict:
    """Return timeseries anomaly data for an observability graph."""
    scenario = _active_scenario
    graph_key = graph_name.lower().strip()

    hit = _fuzzy_match(graph_key, scenario.anomalous_graphs)
    if hit:
        a = scenario.anomalous_graphs[hit]
        return {
            "graph": hit,
            "status": _anomaly_status(a.stddev),
            "stddev_from_baseline": a.stddev,
            "correlation_with_alert": a.correlation,
            "note": _anomaly_note(hit, a.stddev, a.correlation),
        }

    hit = _fuzzy_match(graph_key, scenario.red_herrings)
    if hit:
        rh = scenario.red_herrings[hit]
        return {
            "graph": hit,
            "status": _anomaly_status(rh.stddev),
            "stddev_from_baseline": rh.stddev,
            "correlation_with_alert": rh.correlation,
            "note": _anomaly_note(hit, rh.stddev, rh.correlation),
        }

    # Unknown graph: normal baseline
    sd = round(random.uniform(0.1, 0.5), 2)
    corr = round(random.uniform(0.05, 0.25), 2)
    return {
        "graph": graph_key,
        "status": "NORMAL",
        "stddev_from_baseline": sd,
        "correlation_with_alert": corr,
        "note": _anomaly_note(graph_key, sd, corr),
    }


def check_recent_deployments(service: str = "", hours_back: int = 24) -> str:
    """Return deployment events for a service (or all services) in the past N hours."""
    scenario = _active_scenario
    if not scenario.deployments:
        return "No deployment records found in the requested window."

    service_key = service.lower().strip()
    results = []
    for d in scenario.deployments:
        if not service_key or service_key in d.service.lower() or d.service.lower() in service_key:
            results.append(str(d))

    if not results:
        return f"No deployments found for '{service}' in the last {hours_back}h."

    header = f"Deployments in the last {hours_back}h" + (f" for '{service}'" if service else "") + ":"
    return header + "\n" + "\n".join(results)
