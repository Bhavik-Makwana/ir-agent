import uuid

from google.genai import types
from agent import Agent
from event_bus import event_bus
from simulation import query_logs


LOG_TOOL_DECLARATIONS = [
    {
        "name": "query_logs",
        "description": "Query application logs for a specific service and time range.",
        "parameters": {
            "type": "object",
            "properties": {
                "service":      {"type": "string", "description": "The name of the service (e.g., 'billing-service')"},
                "start_time":   {"type": "string", "description": "Start time in YYYY-MM-DD HH:MM format"},
                "end_time":     {"type": "string", "description": "End time in YYYY-MM-DD HH:MM format"},
                "filter_query": {"type": "string", "description": "Optional text to filter logs (e.g., 'error', '500', 'timeout')"},
            },
            "required": ["service", "start_time", "end_time"],
        },
    }
]

LOG_AVAILABLE_TOOLS = {d["name"] for d in LOG_TOOL_DECLARATIONS}


def log_dispatch(tool_call) -> types.Part:
    def part(response):
        return types.Part(function_response=types.FunctionResponse(
            id=tool_call.id, name=tool_call.name, response=response,
        ))

    if tool_call.name == "query_logs":
        args = dict(tool_call.args) if tool_call.args else {}
        return part({"logs": query_logs(**args)})
    return part({"error": f"Unknown tool: {tool_call.name}"})


def ask_log_subagent(query: str) -> str:
    agent_name = f"Log-Subagent-{uuid.uuid4().hex[:6]}"
    event_bus.emit("subagent_start", {"agent": agent_name, "query": query})
    log_agent = Agent(
        name=agent_name,
        system_instruction=(
            "You are a logging expert. When investigating a service:\n"
            "1. ALWAYS make your first call with no filter_query to see ALL log entries.\n"
            "2. Only use filter_query on follow-up calls if you need to narrow down volume.\n"
            "Reason: critical root-cause entries (INFO/WARN level) are often missed by filters.\n"
            "Summarise all notable entries — not just errors."
        ),
        tool_declarations=LOG_TOOL_DECLARATIONS,
        dispatch_func=log_dispatch,
        max_turns=5,
    )
    result = log_agent.run(query)
    event_bus.emit("subagent_done", {"agent": agent_name, "result": result[:300]})
    return result
