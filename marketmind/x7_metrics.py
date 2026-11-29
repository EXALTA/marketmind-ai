"""Prometheus metrics for every run (cost, latency, errors, outcomes). Scraped at GET /metrics.
If prometheus_client is not installed the functions do nothing, so the core never depends on monitoring."""

from __future__ import annotations

try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
    ENABLED = True
except ImportError:  # pragma: no cover
    ENABLED = False

if ENABLED:
    RUNS = Counter("marketmind_runs_total", "Finished runs by outcome", ["outcome", "architecture"])
    RUN_SECONDS = Histogram("marketmind_run_seconds", "Run time until approval request or finish",
                            buckets=(1, 2, 5, 10, 20, 30, 60, 120, 300))
    LLM_CALLS = Counter("marketmind_llm_calls_total", "LLM calls")
    TOOL_CALLS = Counter("marketmind_tool_calls_total", "Tool calls")
    COST = Counter("marketmind_cost_usd_total", "Model cost in USD")
    TOKENS = Counter("marketmind_tokens_total", "Tokens", ["kind"])
    BLOCKED = Counter("marketmind_blocked_inputs_total", "Requests blocked by input guardrails")
    QUARANTINED = Counter("marketmind_quarantined_passages_total", "Retrieved passages quarantined (injection)")
    CRITIC_ISSUES = Counter("marketmind_critic_issues_total", "Issues found by the critic")
    REPLANS = Counter("marketmind_replans_total", "Plans changed because evidence contradicted them")
    APPROVALS = Counter("marketmind_approvals_total", "Human decisions", ["decision"])
    WAITING = Gauge("marketmind_approvals_waiting", "Runs waiting for a human decision")
    ERRORS = Counter("marketmind_errors_total", "Runs that crashed", ["stage"])


def observe_run(state: dict, seconds: float, outcome: str) -> None:
    if not ENABLED:
        return
    usage = state.get("usage") or {}
    RUNS.labels(outcome=outcome, architecture=state.get("architecture", "team")).inc()
    RUN_SECONDS.observe(seconds)
    LLM_CALLS.inc(usage.get("llm_calls", 0))
    TOOL_CALLS.inc(usage.get("tool_calls", 0))
    COST.inc(usage.get("cost_usd", 0.0))
    TOKENS.labels(kind="prompt").inc(usage.get("prompt_tokens", 0))
    TOKENS.labels(kind="completion").inc(usage.get("completion_tokens", 0))
    events = state.get("events", [])
    if state.get("blocked"):
        BLOCKED.inc()
    QUARANTINED.inc(sum(len(e.get("passages", [])) for e in events if e.get("type") == "quarantined"))
    CRITIC_ISSUES.inc(sum(len(e.get("issues", [])) for e in events if e.get("type") == "critic"))
    REPLANS.inc(sum(e.get("type") == "replan" for e in events))


def decision(kind: str) -> None:
    if ENABLED:
        APPROVALS.labels(decision=kind).inc()


def waiting(count: int) -> None:
    if ENABLED:
        WAITING.set(count)


def error(stage: str) -> None:
    if ENABLED:
        ERRORS.labels(stage=stage).inc()


def render() -> tuple[bytes, str]:
    if not ENABLED:
        return b"# prometheus_client not installed\n", "text/plain"
    return generate_latest(), CONTENT_TYPE_LATEST
