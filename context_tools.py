from google.genai import types
from context import shared_context

CONTEXT_TOOL_DECLARATIONS = [
    {
        "name": "update_context",
        "description": "Add a fact about a specific node (asset) in the context graph.",
        "parameters": {
            "type": "object",
            "properties": {
                "asset": {"type": "string", "description": "The name of the asset (e.g., 'billing-service')"},
                "fact": {"type": "string", "description": "The specific fact or discovery (e.g., 'high error rate')"}
            },
            "required": ["asset", "fact"]
        }
    },
    {
        "name": "add_edge",
        "description": "Add a relationship (edge) between two nodes in the context graph to map dependencies.",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "The source node name"},
                "target": {"type": "string", "description": "The target node name"},
                "relationship": {"type": "string", "description": "Type of relationship (e.g., 'depends_on', 'manages', 'triggers')"}
            },
            "required": ["source", "target", "relationship"]
        }
    },
    {
        "name": "read_context",
        "description": "Read the entire shared context graph including all nodes, facts, and edges.",
        "parameters": {"type": "object"}
    }
]

CONTEXT_AVAILABLE_TOOLS = {decl["name"] for decl in CONTEXT_TOOL_DECLARATIONS}

def context_dispatch(tool_call) -> types.Part:
    print(f"[Context] Executing tool: {tool_call.name}")
    
    if tool_call.name == "update_context":
        result = shared_context.update_context(**tool_call.args)
    elif tool_call.name == "add_edge":
        result = shared_context.add_edge(**tool_call.args)
    elif tool_call.name == "read_context":
        result = shared_context.read_context()
    else:
        result = f"Error: Tool '{tool_call.name}' not found."

    return types.Part(
        function_response=types.FunctionResponse(
            id=tool_call.id,
            name=tool_call.name,
            response={"result": result}
        )
    )
