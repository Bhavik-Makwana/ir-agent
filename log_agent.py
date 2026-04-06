import uuid

from google.genai import types
from agent import Agent
from event_bus import event_bus


def query_logs(service: str, start_time: str, end_time: str, filter_query: str = "") -> str:
    if service == "billing service" and "500" in filter_query:
        return (
            "ERROR 2026-04-05 16:01:23 [billing-service] Database connection timeout\n"
            "ERROR 2026-04-05 16:02:01 [billing-service] Database connection timeout"
        )
    return f"No matching logs found for {service}."


LOG_TOOL_DECLARATIONS = [
    {
        "name": "query_logs",
        "description": "Query application logs for a specific service and time range.",
        "parameters": {
            "type": "object",
            "properties": {
                "service":      {"type": "string", "description": "The name of the service (e.g., 'billing service')"},
                "start_time":   {"type": "string", "description": "Start time in YYYY-MM-DD HH:MM format"},
                "end_time":     {"type": "string", "description": "End time in YYYY-MM-DD HH:MM format"},
                "filter_query": {"type": "string", "description": "Optional text to filter logs (e.g., 'error', '500')"},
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
        return part({"logs": query_logs(**tool_call.args)})
    return part({"error": f"Unknown tool: {tool_call.name}"})


def ask_log_subagent(query: str) -> str:
    agent_name = f"Log-Subagent-{uuid.uuid4().hex[:6]}"
    event_bus.emit("subagent_start", {"agent": agent_name, "query": query})
    log_agent = Agent(
        name=agent_name,
        system_instruction="You are a logging expert. Use your query_logs tool to retrieve relevant logs based on the user's request. Summarize the findings.",
        tool_declarations=LOG_TOOL_DECLARATIONS,
        dispatch_func=log_dispatch,
        max_turns=5,
    )
    result = log_agent.run(query)
    event_bus.emit("subagent_done", {"agent": agent_name, "result": result[:300]})
    return result
