import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import TOOL_DECLARATIONS, AVAILABLE_TOOLS_LIST, dispatch

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

config = types.GenerateContentConfig(
    tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
    thinking_config=types.ThinkingConfig(include_thoughts=True),
    system_instruction="You are a senior SRE at Google.",
    tool_config=types.ToolConfig(
        function_calling_config=types.FunctionCallingConfig(
            mode="VALIDATED"
        ),
    ),
    automatic_function_calling=types.AutomaticFunctionCallingConfig(
        disable=True
    ),

)

INITIAL_MESSAGE = (
    "I received an alert saying I'm getting a lot of 500 errors on my billing service, "
    "help me investigate. The alert triggered at 2026-04-05 16:00"
)

contents = [
    types.Content(role="user", parts=[types.Part(text=INITIAL_MESSAGE)])
]

MAX_TURNS = 10

for turn in range(MAX_TURNS):
    print(f"Turn: {turn}")
    response = client.models.generate_content(
        model="gemini-3-flash-preview",
        config=config,
        contents=contents,
    )

    function_called = False
    function_response_parts = []
    model_message = response.candidates[0].content
    
    for part in model_message.parts:
        if part.thought:
            print(f"\033[36mThought: {part.text}\033[0m")
        if part.function_call:
            function_called = True
            function_response_parts.append(dispatch(part.function_call))
        elif part.text:
            print(part.text)

    if function_called:
        contents.append(model_message)
        contents.append(types.Content(role="user", parts=function_response_parts))
    else:
        break
