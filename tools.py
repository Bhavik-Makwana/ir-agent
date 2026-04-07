import concurrent.futures
import logging

from google.genai import types
from log_agent import ask_log_subagent
from context_tools import CONTEXT_TOOL_DECLARATIONS, CONTEXT_AVAILABLE_TOOLS, context_dispatch
from context import shared_context
from agent import Agent
from skills import get_skill
from event_bus import event_bus
from simulation import check_graph as sim_check_graph, check_recent_deployments as sim_check_deployments

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def check_graph(graph_name: str, start_time: str, end_time: str) -> dict:
    return sim_check_graph(graph_name, start_time, end_time)


def check_recent_deployments(service: str = "", hours_back: int = 24) -> str:
    return sim_check_deployments(service=service, hours_back=hours_back)


def _run_challenger(report: dict) -> dict:
    """
    Spin up a Challenger agent that evaluates the quality of the incident report.
    Returns {"verdict": "pass"|"fail", "critique": str}.
    """
    context_snapshot = shared_context.read_context()

    challenger = Agent(
        name="Challenger",
        system_instruction=(
            "You are a rigorous incident review board evaluating an investigator's report.\n\n"
            "Evaluate the report on these criteria:\n"
            "1. Root cause: Is it specific enough? Is causality established, not just correlation?\n"
            "2. Evidence: Does the evidence in the context graph actually support the root cause?\n"
            "3. Gaps: Were any plausible alternative causes not investigated or ruled out?\n"
            "4. Mitigation: Is the proposed mitigation directly addressing the stated root cause? "
            "Is it actionable?\n\n"
            "Respond in this EXACT format (no other text):\n"
            "VERDICT: pass\n"
            "CRITIQUE: <brief assessment of report quality>\n\n"
            "OR:\n\n"
            "VERDICT: fail\n"
            "CRITIQUE: <specific gaps the investigator must address before resubmitting>"
        ),
        tool_declarations=[],
        dispatch_func=lambda tc: types.Part(
            function_response=types.FunctionResponse(id=tc.id, name=tc.name, response={})
        ),
        max_turns=3,
    )

    prompt = (
        f"Incident report:\n"
        f"Root cause: {report.get('root_cause')}\n"
        f"Evidence: {report.get('evidence')}\n"
        f"Affected services: {report.get('affected_services')}\n"
        f"Customer impact: {report.get('customer_impact')}\n"
        f"Mitigation: {report.get('mitigation')}\n\n"
        f"Context graph accumulated during investigation:\n{context_snapshot}"
    )

    event_bus.emit("challenger_start", {"report": {k: str(v)[:200] for k, v in report.items()}})
    raw = challenger.run(prompt)
    event_bus.emit("challenger_done", {"raw": raw[:400]})

    verdict = "fail"
    critique = raw
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("VERDICT:"):
            verdict = "pass" if "pass" in stripped.lower() else "fail"
        if stripped.upper().startswith("CRITIQUE:"):
            critique = stripped.split(":", 1)[1].strip()

    return {"verdict": verdict, "critique": critique}


def submit_findings(
    root_cause: str,
    evidence: str,
    affected_services: str,
    customer_impact: str,
    mitigation: str,
) -> str:
    """
    Called when the investigator has identified the root cause and is ready to
    submit a mitigation recommendation. Routes through the Challenger review board.
    """
    report = {
        "root_cause": root_cause,
        "evidence": evidence,
        "affected_services": affected_services,
        "customer_impact": customer_impact,
        "mitigation": mitigation,
    }
    event_bus.emit("findings_proposed", {"report": {k: v[:200] for k, v in report.items()}})
    result = _run_challenger(report)

    if result["verdict"] == "pass":
        shared_context.set_findings(report)
        return (
            f"Report ACCEPTED by the review board.\n"
            f"Review note: {result['critique']}\n\n"
            f"Your findings have been recorded. Investigation complete."
        )
    else:
        return (
            f"Report REJECTED by the review board. Address the following before resubmitting:\n"
            f"{result['critique']}\n\n"
            f"Continue investigating and call 'submit_findings' again once gaps are addressed."
        )


# ---------------------------------------------------------------------------
# Tool declarations
# ---------------------------------------------------------------------------

INVESTIGATOR_TOOL_DECLARATIONS = [
    {
        "name": "check_recent_deployments",
        "description": (
            "Check the deployment history for one or all services. "
            "Always call this early — recent deployments are a common root cause. "
            "Leave service empty to get all recent deployments."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "service":    {"type": "string", "description": "Service name to filter by, or leave empty for all services"},
                "hours_back": {"type": "integer", "description": "How many hours of history to look back (default 24)"},
            },
        },
    },
    {
        "name": "check_graph",
        "description": (
            "Get timeseries anomaly data for an observability graph. "
            "Use this to check metrics like error_rate, latency, connection counts, etc. "
            "Graph name format: '<service>.<metric>' e.g. 'billing-service.error_rate'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "graph_name": {"type": "string", "description": "The graph to retrieve (e.g. 'billing-db.active_connections')"},
                "start_time": {"type": "string", "description": "Start time YYYY-MM-DD HH:MM"},
                "end_time":   {"type": "string", "description": "End time YYYY-MM-DD HH:MM"},
            },
            "required": ["graph_name", "start_time", "end_time"],
        },
    },
    {
        "name": "ask_log_subagent",
        "description": (
            "Delegate log investigation to the logging expert subagent. "
            "Provide a detailed query including service name, timeframe, and what to look for."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Detailed request (e.g. 'Check billing-service logs around 2026-04-05 16:00 for 500 errors and timeouts')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "activate_skill",
        "description": "Load specialized procedural guidance for the current task by skill name.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Skill name to activate."},
            },
            "required": ["name"],
        },
    },
] + CONTEXT_TOOL_DECLARATIONS

TOOL_DECLARATIONS = INVESTIGATOR_TOOL_DECLARATIONS + [
    {
        "name": "submit_findings",
        "description": (
            "Submit your incident report once you have identified the root cause and can recommend "
            "a mitigation. Your report will be reviewed by a challenge board. "
            "Do NOT call this until you have checked both logs and metrics for implicated services."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "root_cause": {
                    "type": "string",
                    "description": "Specific root cause — what failed, why, and when it started.",
                },
                "evidence": {
                    "type": "string",
                    "description": "Concrete evidence supporting the root cause: log lines, metric values, timestamps.",
                },
                "affected_services": {
                    "type": "string",
                    "description": "Comma-separated list of affected services and how each is impacted.",
                },
                "customer_impact": {
                    "type": "string",
                    "description": "What customers are experiencing right now.",
                },
                "mitigation": {
                    "type": "string",
                    "description": "Actionable steps to mitigate the issue. Be specific — commands, config changes, rollbacks.",
                },
            },
            "required": ["root_cause", "evidence", "affected_services", "customer_impact", "mitigation"],
        },
    },
]

INVESTIGATOR_AVAILABLE_TOOLS = {d["name"] for d in INVESTIGATOR_TOOL_DECLARATIONS}
AVAILABLE_TOOLS = {d["name"] for d in TOOL_DECLARATIONS}


# ---------------------------------------------------------------------------
# Dispatch helpers
# ---------------------------------------------------------------------------

def _part(tool_call, response: dict) -> types.Part:
    return types.Part(function_response=types.FunctionResponse(
        id=tool_call.id, name=tool_call.name, response=response,
    ))


INVESTIGATOR_HANDLERS = {
    "check_recent_deployments": lambda tc: _part(tc, {"result": check_recent_deployments(**dict(tc.args))}),
    "check_graph":              lambda tc: _part(tc, {"result": check_graph(**dict(tc.args))}),
    "ask_log_subagent":         lambda tc: _part(tc, {"result": ask_log_subagent(**dict(tc.args))}),
    "activate_skill":           lambda tc: _part(tc, {"result": get_skill(**dict(tc.args))}),
}

MAIN_HANDLERS = {
    "submit_findings": lambda tc: _part(tc, {"result": submit_findings(**dict(tc.args))}),
}


def investigator_dispatch(tool_call) -> types.Part:
    if tool_call.name in INVESTIGATOR_HANDLERS:
        return INVESTIGATOR_HANDLERS[tool_call.name](tool_call)
    if tool_call.name in CONTEXT_AVAILABLE_TOOLS:
        return context_dispatch(tool_call)
    return _part(tool_call, {"error": f"Unknown tool: {tool_call.name}"})


def dispatch(tool_call) -> types.Part:
    if tool_call.name in INVESTIGATOR_AVAILABLE_TOOLS:
        return investigator_dispatch(tool_call)
    if tool_call.name in MAIN_HANDLERS:
        return MAIN_HANDLERS[tool_call.name](tool_call)
    return _part(tool_call, {"error": f"Unknown tool: {tool_call.name}"})


# ---------------------------------------------------------------------------
# Branch agent runner
# ---------------------------------------------------------------------------

def run_single_branch(index: int, hypothesis: str) -> tuple[str, str]:
    agent_name = f"Branch-{index}-{hypothesis[:20].strip()}"
    event_bus.emit("branch_start", {"hypothesis": hypothesis, "agent_name": agent_name})

    branch_agent = Agent(
        name=agent_name,
        system_instruction=(
            "You are an investigator examining a specific hypothesis. "
            "Use your tools to gather evidence. "
            "Record every finding with update_context and map dependencies with add_edge. "
            "Investigate until you have confirmed OR ruled out the hypothesis. "
            "Return a concise summary: what you found, what it means, and your confidence."
        ),
        tool_declarations=INVESTIGATOR_TOOL_DECLARATIONS,
        dispatch_func=investigator_dispatch,
        max_turns=8,
    )

    # Branches run a single bounded session — they investigate one hypothesis and return.
    # Only the main agent loops via run_until_resolved.
    result = branch_agent.run(hypothesis)

    event_bus.emit("branch_done", {"hypothesis": hypothesis, "agent_name": agent_name, "result": result[:300]})
    return agent_name, f"### Results for: {hypothesis}\n{result}\n"


def explore_hypotheses(hypotheses: list[str]) -> str:
    if not hypotheses:
        return "No hypotheses provided."

    event_bus.emit("branch_launch", {"hypotheses": hypotheses, "count": len(hypotheses)})
    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hypotheses)) as executor:
        futures = {executor.submit(run_single_branch, i, hyp): hyp for i, hyp in enumerate(hypotheses)}

        for future in concurrent.futures.as_completed(futures):
            hyp = futures[future]
            try:
                agent_name, data = future.result()
                results.append(data)
            except Exception as exc:
                results.append(f"### Results for: {hyp}\nBranch failed: {exc}\n")
                event_bus.emit("branch_done", {
                    "hypothesis": hyp,
                    "agent_name": f"Branch-?",
                    "error": str(exc),
                })

    event_bus.emit("branch_all_done", {"count": len(hypotheses)})
    return "\n".join(results)
