import random
from google.genai import types
from pydantic import BaseModel, Field
from log_agent import ask_log_subagent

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

TOOL_DECLARATIONS = [
    {
        "name": "check_graph",
        "description": "get the timeseries data for an observability graph in system health monitoring",
        "parameters": {
            "type": "object",
            "properties": {
                "graph_name": {
                    "type": "string",
                    "description": "The graph to retrieve data for",
                },
                "start_time": {
                    "type": "string",
                    "description": "when to start looking at the timeseries data from in the format YYYY-MM-DD HH:MM",
                },
                "end_time": {
                    "type": "string",
                    "description": "when to stop looking at the timeseries data from in the format YYYY-MM-DD HH:MM",
                },
            },
            "required": ["graph_name", "start_time", "end_time"],
        },
    },
    {
        "name": "resolved",
        "description": "Call when the investigation is complete or no meaningful further action can be taken",
        "parameters": {
            "type": "object",
        },
    },
    {
        "name": "ask_log_subagent",
        "description": "Ask the logging expert subagent to investigate logs. Provide a detailed query including the service, timeframe, and what to look for.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The request for the log subagent (e.g., 'Check the logs for billing service around 2026-04-05 16:00 for 500 errors')",
                },
            },
            "required": ["query"],
        },
    }
]

AVAILABLE_TOOLS = {decl["name"] for decl in TOOL_DECLARATIONS}
AVAILABLE_TOOLS_LIST = [decl["name"] for decl in TOOL_DECLARATIONS]

def dispatch(tool_call) -> types.Part:
    print(tool_call)
    if tool_call.name not in AVAILABLE_TOOLS:
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"error": f"Tool '{tool_call.name}' does not exist. Available tools: {', '.join(AVAILABLE_TOOLS)}"},
            )
        )

    if tool_call.name == "check_graph":
        result = check_graph(**tool_call.args)
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"result": result.model_dump()},
            )
        )
    elif tool_call.name == "resolved":
        result = resolved()
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"result": result},
            )
        )
    elif tool_call.name == "ask_log_subagent":
        result = ask_log_subagent(**tool_call.args)
        return types.Part(
            function_response=types.FunctionResponse(
                id=tool_call.id,
                name=tool_call.name,
                response={"result": result},
            )
        )


