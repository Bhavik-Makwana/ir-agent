import os
import queue
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

class Agent:
    def __init__(self, name: str, system_instruction: str, tool_declarations: list, dispatch_func: callable, max_turns: int = 10, signal_handler: callable = None):
        self.name = name
        self.dispatch_func = dispatch_func
        self.max_turns = max_turns
        self.signal_handler = signal_handler
        self.signal_queue = queue.Queue()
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

    def send_signal(self, signal: dict):
        """Asynchronously send a signal to the agent."""
        self.signal_queue.put(signal)

    def run(self, message: str) -> str:
        self.contents = [types.Content(role="user", parts=[types.Part(text=message)])]
        final_response_text = ""

        for turn in range(self.max_turns):
            # Process any pending signals before the turn
            while not self.signal_queue.empty():
                try:
                    signal = self.signal_queue.get_nowait()
                    if self.signal_handler:
                        self.signal_handler(self, signal)
                except queue.Empty:
                    break

            print(f"[{self.name}] Turn: {turn}")
            response = self.client.models.generate_content(
                model="gemini-3-flash-preview",
                config=self.config,
                contents=self.contents,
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
                self.contents.append(model_message)
                self.contents.append(types.Content(role="user", parts=function_response_parts))
            else:
                return final_response_text
                
        return final_response_text or "Max turns reached without a final answer."

    def add_to_context(self, message: str):
        """Appends a new message to the agent's context from external sources."""
        # Strip thought_signature from existing history to prevent signature validation errors
        for content in self.contents:
            if content.role == "model":
                for part in content.parts:
                    if getattr(part, 'thought_signature', None):
                        part.thought_signature = None
        self.contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
