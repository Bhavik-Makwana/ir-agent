import random
import concurrent.futures
from google.genai import types
from pydantic import BaseModel, Field
from log_agent import ask_log_subagent
from context_tools import CONTEXT_TOOL_DECLARATIONS, CONTEXT_AVAILABLE_TOOLS, context_dispatch
from agent import Agent
from skills import get_skill
from event_bus import event_bus

class TimeSeriesData(BaseModel):
    correlation: float = Field(description="correlation with the alerting metric")
    stddev: float = Field(description="Stddev from the alerting metric")

def check_graph(graph_name: str, start_time: str, end_time: str) -> TimeSeriesData:
    return TimeSeriesData(
        correlation=random.uniform(0.5, 0.7),
        stddev=random.uniform(0.1, 0.3),
    )

def resolved():
    return True

# Investigator Tools for the branches
INVESTIGATOR_TOOL_DECLARATIONS = [
    {
        "name": "check_graph",
        "description": "get the timeseries data for an observability graph in system health monitoring",
        "parameters": {
            "type": "object",
            "properties": {
                "graph_name": {"type": "string", "description": "The graph to retrieve data for"},
                "start_time": {"type": "string", "description": "when to start looking at the timeseries data from in the format YYYY-MM-DD HH:MM"},
                "end_time": {"type": "string", "description": "when to stop looking at the timeseries data from in the format YYYY-MM-DD HH:MM"},
            },
            "required": ["graph_name", "start_time", "end_time"],
        },
    },
    {
        "name": "ask_log_subagent",
        "description": "Ask the logging expert subagent to investigate logs. Provide a detailed query including the service, timeframe, and what to look for.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The request for the log subagent (e.g., 'Check the logs for billing service around 2026-04-05 16:00 for 500 errors')"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "activate_skill",
        "description": "Activates a specialized agent skill by name to receive expert procedural guidance for the current task.",
        "parameters": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "The name of the skill to activate."
                },
            },
            "required": ["name"],
        },
    }
] + CONTEXT_TOOL_DECLARATIONS

INVESTIGATOR_AVAILABLE_TOOLS = {decl["name"] for decl in INVESTIGATOR_TOOL_DECLARATIONS}

def investigator_dispatch(tool_call) -> types.Part:
    print(f"[Branch] Executing tool: {tool_call.name}")
    if tool_call.name not in INVESTIGATOR_AVAILABLE_TOOLS:
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"error": f"Tool '{tool_call.name}' does not exist."}
        ))
        
    if tool_call.name == "check_graph":
        result = check_graph(**tool_call.args)
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"result": result.model_dump()}
        ))
    elif tool_call.name == "ask_log_subagent":
        result = ask_log_subagent(**tool_call.args)
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"result": result}
        ))
    elif tool_call.name == "activate_skill":
        result = get_skill(**tool_call.args)
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"result": result}
        ))
    elif tool_call.name in CONTEXT_AVAILABLE_TOOLS:
        return context_dispatch(tool_call)

def run_single_branch(hypothesis: str) -> str:
    agent_name = f"Branch-{hypothesis[:15]}"
    event_bus.emit("branch_start", {"hypothesis": hypothesis, "agent_name": agent_name})
    branch_agent = Agent(
        name=agent_name,
        system_instruction="You are an investigator looking into a specific hypothesis. Use your tools to find evidence. IMPORTANT: Use update_context to record your findings for the shared context graph. Return a brief summary of what you found.",
        tool_declarations=INVESTIGATOR_TOOL_DECLARATIONS,
        dispatch_func=investigator_dispatch,
        max_turns=5
    )
    result = branch_agent.run(hypothesis)
    return f"### Results for: {hypothesis}\n{result}\n"

def explore_hypotheses(hypotheses: list[str]) -> str:
    print(f"\n[Orchestrator] Launching {len(hypotheses)} parallel branches...\n")
    event_bus.emit("branch_launch", {"hypotheses": hypotheses, "count": len(hypotheses)})
    results = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(hypotheses)) as executor:
        future_to_hypothesis = {executor.submit(run_single_branch, hyp): hyp for hyp in hypotheses}

        for future in concurrent.futures.as_completed(future_to_hypothesis):
            hyp = future_to_hypothesis[future]
            try:
                data = future.result()
                results.append(data)
                event_bus.emit("branch_done", {
                    "hypothesis": hyp,
                    "agent_name": f"Branch-{hyp[:15]}",
                    "result": data[:300],
                })
            except Exception as exc:
                results.append(f"### Results for: {hyp}\nBranch failed with exception: {exc}\n")
                event_bus.emit("branch_done", {
                    "hypothesis": hyp,
                    "agent_name": f"Branch-{hyp[:15]}",
                    "error": str(exc),
                })

    event_bus.emit("branch_all_done", {"count": len(hypotheses)})
    return "\n".join(results)

# Main Agent Tools
TOOL_DECLARATIONS = INVESTIGATOR_TOOL_DECLARATIONS + [
    {
        "name": "resolved",
        "description": "Call when the investigation is complete or no meaningful further action can be taken",
        "parameters": {"type": "object"},
    },
    {
        "name": "explore_hypotheses",
        "description": "Explore multiple hypotheses in parallel. Provide a list of specific investigations to run concurrently.",
        "parameters": {
            "type": "object",
            "properties": {
                "hypotheses": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "A list of hypotheses or tasks to investigate (e.g., ['Check billing-db for timeouts', 'Check api-gateway logs'])"
                },
            },
            "required": ["hypotheses"],
        },
    }
]

AVAILABLE_TOOLS = {decl["name"] for decl in TOOL_DECLARATIONS}

def dispatch(tool_call) -> types.Part:
    if tool_call.name not in AVAILABLE_TOOLS:
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"error": f"Tool '{tool_call.name}' does not exist."}
        ))

    if tool_call.name in INVESTIGATOR_AVAILABLE_TOOLS:
        return investigator_dispatch(tool_call)
    elif tool_call.name == "resolved":
        result = resolved()
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"result": result}
        ))
    elif tool_call.name == "explore_hypotheses":
        result = explore_hypotheses(**tool_call.args)
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response={"result": result}
        ))
