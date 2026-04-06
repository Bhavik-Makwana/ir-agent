import threading
from google.genai import types
from agent import Agent
from event_bus import event_bus

_counter = 0
_counter_lock = threading.Lock()

# Mock function to simulate reading logs
def query_logs(service: str, start_time: str, end_time: str, filter_query: str = "") -> str:
    print(f"[Log Subagent] Querying logs for {service} from {start_time} to {end_time} with filter: '{filter_query}'")
    
    if service == "billing service" and "500" in filter_query:
        return "ERROR 2026-04-05 16:01:23 [billing-service] Database connection timeout\nERROR 2026-04-05 16:02:01 [billing-service] Database connection timeout"
    
    return f"No matching logs found for {service}."

# Tools for the log subagent
LOG_TOOL_DECLARATIONS = [
    {
        "name": "query_logs",
        "description": "Query application logs for a specific service and time range.",
        "parameters": {
            "type": "object",
            "properties": {
                "service": {
                    "type": "string",
                    "description": "The name of the service (e.g., 'billing service')",
                },
                "start_time": {
                    "type": "string",
                    "description": "Start time in YYYY-MM-DD HH:MM format",
                },
                "end_time": {
                    "type": "string",
                    "description": "End time in YYYY-MM-DD HH:MM format",
                },
                "filter_query": {
                    "type": "string",
                    "description": "Optional text to filter logs (e.g., 'error', '500')",
                },
            },
            "required": ["service", "start_time", "end_time"],
        },
    }
]

LOG_AVAILABLE_TOOLS = {decl["name"] for decl in LOG_TOOL_DECLARATIONS}

# Dispatcher for log subagent tools
def log_dispatch(tool_call) -> types.Part:
    print(f"[Log Subagent] Executing tool: {tool_call.name}")
    if tool_call.name not in LOG_AVAILABLE_TOOLS:
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"error": f"Tool '{tool_call.name}' does not exist."},
            )
        )

    if tool_call.name == "query_logs":
        # Pass the extracted arguments to the actual function
        result = query_logs(**tool_call.args)
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"logs": result},
            )
        )

# Function to be called by the main agent
def ask_log_subagent(query: str) -> str:
    global _counter
    with _counter_lock:
        _counter += 1
        agent_name = f"Log-Subagent-{_counter}"
    event_bus.emit("subagent_start", {"agent": agent_name, "query": query})
    log_agent = Agent(
        name=agent_name,
        system_instruction="You are a logging expert. Use your query_logs tool to retrieve relevant logs based on the user's request. Summarize the findings.",
        tool_declarations=LOG_TOOL_DECLARATIONS,
        dispatch_func=log_dispatch,
        max_turns=5
    )
    result = log_agent.run(query)
    event_bus.emit("subagent_done", {"agent": agent_name, "result": result[:300]})
    return result
