import logging
import os
import queue

from google import genai
from google.genai import types
from event_bus import event_bus

logger = logging.getLogger(__name__)

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return _client


class Agent:
    def __init__(
        self,
        name: str,
        system_instruction: str,
        tool_declarations: list,
        dispatch_func: callable,
        max_turns: int = 10,
        model: str = "gemini-3-flash-preview", # Do not change
        signal_handler: callable = None,
    ):
        self.name = name
        self.model = model
        self.dispatch_func = dispatch_func
        self.max_turns = max_turns
        self.signal_handler = signal_handler
        self.signal_queue = queue.Queue()
        self.contents = []

        tools = [types.Tool(function_declarations=tool_declarations)] if tool_declarations else None
        allowed_names = [d["name"] for d in tool_declarations] if tool_declarations else None
        self.config = types.GenerateContentConfig(
            tools=tools,
            thinking_config=types.ThinkingConfig(include_thoughts=True),
            system_instruction=system_instruction,
            tool_config=types.ToolConfig(
                function_calling_config=types.FunctionCallingConfig(
                    mode="VALIDATED",
                    allowed_function_names=allowed_names,
                )
            ) if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True) if tools else None,
        )

    def send_signal(self, signal: dict):
        self.signal_queue.put(signal)

    def run(self, message: str) -> str:
        """Run a single bounded session (up to max_turns). Returns the final text response."""
        event_bus.emit("agent_start", {"agent": self.name, "message": message})
        self.contents = [types.Content(role="user", parts=[types.Part(text=message)])]
        final_response_text = ""

        for turn in range(self.max_turns):
            # Drain any queued signals before each turn
            while not self.signal_queue.empty():
                try:
                    signal = self.signal_queue.get_nowait()
                    if self.signal_handler:
                        event_bus.emit("agent_signal", {
                            "agent": self.name,
                            "signal_type": signal.get("type"),
                            "message": signal.get("message", ""),
                        })
                        self.signal_handler(self, signal)
                except queue.Empty:
                    break

            event_bus.emit("agent_turn_start", {"agent": self.name, "turn": turn})
            logger.debug("[%s] Turn %d", self.name, turn)
            response = _get_client().models.generate_content(
                model=self.model,
                config=self.config,
                contents=self.contents,
            )

            if not response.candidates:
                logger.warning("[%s] Empty candidates on turn %d, stopping.", self.name, turn)
                break

            function_called = False
            function_response_parts = []
            model_message = response.candidates[0].content

            for part in model_message.parts:
                if part.thought:
                    event_bus.emit("agent_thought", {"agent": self.name, "text": part.text})
                if part.function_call:
                    function_called = True
                    args = {}
                    try:
                        args = dict(part.function_call.args) if part.function_call.args else {}
                    except Exception as e:
                        logger.warning("[%s] Failed to extract args: %s", self.name, e)

                    event_bus.emit("agent_tool_call", {
                        "agent": self.name,
                        "tool_name": part.function_call.name,
                        "args": args,
                    })
                    result_part = self.dispatch_func(part.function_call)
                    function_response_parts.append(result_part)

                    result_preview = ""
                    try:
                        resp = result_part.function_response.response
                        as_dict = dict(resp) if hasattr(resp, "keys") else {}
                        val = as_dict.get("result") or as_dict.get("logs") or as_dict.get("error") or str(as_dict)
                        result_preview = str(val)[:400]
                    except Exception as e:
                        logger.warning("[%s] Failed to extract result preview: %s", self.name, e)

                    event_bus.emit("agent_tool_result", {
                        "agent": self.name,
                        "tool_name": part.function_call.name,
                        "result": result_preview,
                    })
                if part.text and not part.thought:
                    final_response_text = part.text
                    event_bus.emit("agent_text", {"agent": self.name, "text": part.text})

            if function_called:
                self.contents.append(model_message)
                self.contents.append(types.Content(role="user", parts=function_response_parts))
            else:
                event_bus.emit("agent_done", {"agent": self.name, "result": final_response_text})
                return final_response_text

        event_bus.emit("agent_done", {"agent": self.name, "result": "Max turns reached."})
        return final_response_text or "Max turns reached without a final answer."

    def run_until_resolved(
        self,
        message: str,
        is_resolved_fn: callable,
        context_getter: callable,
        max_restarts: int = 5,
    ) -> str:
        """
        Run repeatedly, re-seeding with the accumulated context graph after each
        bounded session, until is_resolved_fn() returns True or max_restarts is hit.
        """
        current_message = message
        result = ""

        for restart in range(max_restarts):
            if restart > 0:
                ctx_summary = context_getter()
                current_message = (
                    f"INVESTIGATION CHECKPOINT — session {restart + 1} of {max_restarts}.\n\n"
                    f"Your previous session ended before the investigation was resolved. "
                    f"Below is everything accumulated so far in the shared context graph. "
                    f"Read it carefully, identify what is still unknown or unconfirmed, "
                    f"and continue investigating those gaps. "
                    f"Do NOT re-investigate facts already in the graph. "
                    f"When you have sufficient evidence, call 'resolved' with your full conclusion.\n\n"
                    f"Accumulated context graph:\n{ctx_summary}"
                )
                event_bus.emit("agent_restart", {
                    "agent": self.name,
                    "restart": restart,
                    "max_restarts": max_restarts,
                })

            result = self.run(current_message)

            if is_resolved_fn():
                break

        return result

    def add_to_context(self, message: str):
        """Inject an external message into the agent's conversation mid-run."""
        # thought_signature must be cleared when mutating history — the Gemini API
        # rejects replayed thought parts that still carry their original signature.
        for content in self.contents:
            if content.role == "model":
                for part in content.parts:
                    if getattr(part, "thought_signature", None):
                        part.thought_signature = None
        self.contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
