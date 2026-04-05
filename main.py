from google import genai
from google.genai import types
import os
from dotenv import load_dotenv
import base64

load_dotenv()

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')


def check_graph(graph_name: str, start_time: str, end_time: str):
    return f"elevated errors for PaymentsProcessor.ProcessPayment in {graph_name} {start_time} {end_time}"

def query_model(config, contents):
    return client.models.generate_content(
        model="gemini-3-flash-preview",
        config=config,
        contents=contents,
    )

def function_dispatcher(tool_call):
    if tool_call.name == "check_graph":
        result = check_graph(**tool_call.args)
        function_response_part = types.Part.from_function_response(
            name=tool_call.name,
            response={"result": result},
        )
        return function_response_part
    else:
        raise Exception("Invalid tool name")

check_graph_function = {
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
}

client = genai.Client(api_key=GEMINI_API_KEY)
tools = types.Tool(function_declarations=[check_graph_function])
config = types.GenerateContentConfig(
        tools=[tools],
        thinking_config=types.ThinkingConfig(
            include_thoughts=True
            )
        )


contents = [
    types.Content(
        role="user", parts=[types.Part(text="I receieved an alert saying im getting a lot of 500 errors on my billing service, help me investigate. The alert triggered at 2026-04-05 16:00")]
    )
]
response = query_model(config, contents)

for part in response.candidates[0].content.parts:
    if part.thought_signature:
        print(base64.b64encode(part.thought_signature).decode("utf-8"))
    if part.thought:
        print("Thought: ", thought)
    elif part.function_call:
        print("identified a function call")
        function_response_part = function_dispatcher(part.function_call)
        # Append function call and result of the function execution to contents
        contents.append(response.candidates[0].content) # Append the content from the model's response.
        contents.append(types.Content(role="user", parts=[function_response_part])) # Append the function response
        print("Contents", contents)
        final_response = query_model(config, contents)
        print("Final Response")
        print(final_response)
        print(final_response.text)
    else:
        print("No function call found in the response.")
        print(response.text)
