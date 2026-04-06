import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

class Agent:
    def __init__(self, name: str, system_instruction: str, tool_declarations: list, dispatch_func: callable, max_turns: int = 10):
        self.name = name
        self.dispatch_func = dispatch_func
        self.max_turns = max_turns
        self.client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        
        # Configure tools only if they are provided
        tools = [types.Tool(function_declarations=tool_declarations)] if tool_declarations else None
        
        self.config = types.GenerateContentConfig(
            tools=tools,
            thinking_config=types.ThinkingConfig(include_thoughts=True),
            system_instruction=system_instruction,
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(mode="VALIDATED")
            ) if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True) if tools else None,
        )

    def run(self, message: str) -> str:
        contents = [types.Content(role="user", parts=[types.Part(text=message)])]
        final_response_text = ""

        for turn in range(self.max_turns):
            print(f"[{self.name}] Turn: {turn}")
            response = self.client.models.generate_content(
                model="gemini-3-flash-preview",
                config=self.config,
                contents=contents,
            )

            function_called = False
            function_response_parts = []
            model_message = response.candidates[0].content
            
            for part in model_message.parts:
                if part.thought:
                    print(f"\033[36m[{self.name}] Thought: {part.text}\033[0m")
                if part.function_call:
                    function_called = True
                    function_response_parts.append(self.dispatch_func(part.function_call))
                if part.text:
                    print(f"[{self.name}] {part.text}")
                    final_response_text = part.text

            if function_called:
                contents.append(model_message)
                contents.append(types.Content(role="user", parts=function_response_parts))
            else:
                return final_response_text
                
        return final_response_text or "Max turns reached without a final answer."
