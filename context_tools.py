import logging

from google.genai import types
from context import shared_context

logger = logging.getLogger(__name__)

CONTEXT_TOOL_DECLARATIONS = [
    {
        "name": "update_context",
        "description": "Add a fact about a specific node (asset) in the context graph.",
        "parameters": {
            "type": "object",
            "properties": {
                "asset": {"type": "string", "description": "Asset name (e.g., 'billing-service')"},
                "fact":  {"type": "string", "description": "Specific finding (e.g., 'high error rate at 16:00')"},
            },
            "required": ["asset", "fact"],
        },
    },
    {
        "name": "add_edge",
        "description": "Record a dependency or relationship between two assets in the context graph.",
        "parameters": {
            "type": "object",
            "properties": {
                "source":       {"type": "string", "description": "Source node name"},
                "target":       {"type": "string", "description": "Target node name"},
                "relationship": {"type": "string", "description": "Relationship type (e.g., 'depends_on', 'triggers')"},
            },
            "required": ["source", "target", "relationship"],
        },
    },
    {
        "name": "read_context",
        "description": "Read the entire shared context graph — all nodes, facts, and edges.",
        "parameters": {"type": "object"},
    },
]

CONTEXT_AVAILABLE_TOOLS = {decl["name"] for decl in CONTEXT_TOOL_DECLARATIONS}


def context_dispatch(tool_call) -> types.Part:
    logger.debug("[Context] Executing tool: %s", tool_call.name)
    args = dict(tool_call.args) if tool_call.args else {}

    if tool_call.name == "update_context":
        result = shared_context.update_context(**args)
    elif tool_call.name == "add_edge":
        result = shared_context.add_edge(**args)
    elif tool_call.name == "read_context":
        result = shared_context.read_context()
    else:
        result = f"Error: Tool '{tool_call.name}' not found."

    return types.Part(
        function_response=types.FunctionResponse(
            id=tool_call.id,
            name=tool_call.name,
            response={"result": result},
        )
    )
