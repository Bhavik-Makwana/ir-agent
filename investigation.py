"""
Shared investigation runner — used by both main.py (CLI) and server.py (HTTP).
"""

import threading
import logging

from agent import Agent
from tools import TOOL_DECLARATIONS, dispatch
from skills import get_available_skills
from context import shared_context
from event_bus import event_bus
from simulation import get_active_scenario

logger = logging.getLogger(__name__)

MAX_TURNS = 50


def _build_initial_message() -> str:
    scenario = get_active_scenario()
    return (
        f"INCIDENT ALERT — {scenario.description}.\n"
        f"Alert triggered: 2026-04-05 16:00 UTC.\n\n"
        f"Known services: billing-service, billing-db, payment-gateway, auth-service, api-gateway, notification-service.\n"
        f"Useful graph names follow the pattern '<service>.<metric>', e.g.:\n"
        f"  billing-service.error_rate, billing-db.active_connections, billing-db.query_latency_p99,\n"
        f"  payment-gateway.error_rate, api-gateway.5xx_rate, auth-service.error_rate\n\n"
        f"Start by checking recent deployments across all services, then form three hypotheses "
        f"and explore them in parallel with 'explore_hypotheses'."
    )


def _build_system_instruction() -> str:
    available_skills = get_available_skills()
    return f"""You are a senior on-call SRE. Your job is to investigate the incident, identify
the root cause, and produce a mitigation recommendation. You are NOT expected to fix the
issue — only to diagnose it and tell the on-call engineer exactly what to do.

Investigation workflow:
1. Call 'check_recent_deployments' (no service filter) as your FIRST action.
2. Use 'update_context' to record every fact you discover about each asset.
3. Use 'add_edge' to map dependencies (e.g. 'billing-service' depends_on 'billing-db').
4. Use 'read_context' to review accumulated evidence before drawing conclusions.
5. Use 'activate_skill' to load expert guidance for specialised tasks.
6. Call 'submit_findings' when you can clearly state the root cause and a mitigation plan.

Guidelines:
- Rule out recent deployments first.
- Do NOT call 'submit_findings' until you have checked both logs AND metrics for implicated services.
- Your report will be reviewed — every claim needs supporting evidence from your investigation.
- Mitigation steps must be specific and actionable (e.g. "kill the reporting job", "increase max_connections to 200", "roll back to v3.0.9").
- Do NOT use tools outside the supplied set.

Available skills:
{available_skills}"""


def _handle_signal(agent, signal):
    if signal.get("type") == "merge":
        agent.add_to_context(f"System Update: {signal.get('message')}")
    elif signal.get("type") == "throw":
        raise Exception(f"External abort signal: {signal.get('message')}")


def run_investigation(on_complete: callable = None):
    """
    Run a full investigation loop.  Resets shared context before starting.
    Calls on_complete(conclusion) when resolved (or exhausted).
    """
    shared_context.reset()
    event_bus.emit("investigation_start", {"scenario": get_active_scenario().name})

    main_agent = Agent(
        name="Main-SRE",
        system_instruction=_build_system_instruction(),
        tool_declarations=TOOL_DECLARATIONS,
        dispatch_func=dispatch,
        max_turns=MAX_TURNS,
        signal_handler=_handle_signal,
    )

    # Simulate an async escalation signal 5 s into the investigation
    def _send_escalation():
        main_agent.send_signal({
            "type": "merge",
            "message": "Customer impact has escalated — VIP customers are reporting checkout failures.",
        })

    threading.Timer(5.0, _send_escalation).start()

    result = main_agent.run(_build_initial_message())

    conclusion = shared_context.findings or result
    event_bus.emit("investigation_complete", {
        "has_findings": shared_context.has_findings,
        "findings": shared_context.findings,
    })

    if on_complete:
        on_complete(conclusion)

    return conclusion
