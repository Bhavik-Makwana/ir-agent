import json
import threading
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from event_bus import event_bus
from context import shared_context

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_investigation_started = False
_investigation_lock = threading.Lock()


def run_investigation():
    """Runs the full main.py investigation logic in a background thread."""
    import threading as _threading
    from agent import Agent
    from tools import TOOL_DECLARATIONS, dispatch
    from skills import get_available_skills

    INITIAL_MESSAGE = (
        "I received an alert saying I'm getting a lot of 500 errors on my billing service, "
        "help me investigate. The alert triggered at 2026-04-05 16:00 "
        "Come up with three hypotheses to explore."
    )

    def handle_agent_signal(agent, signal):
        if signal.get("type") == "merge":
            agent.add_to_context(f"System Update: {signal.get('message')}")
        elif signal.get("type") == "throw":
            raise Exception(f"External abort signal: {signal.get('message')}")

    available_skills = get_available_skills()
    system_instruction = f"""You are a senior SRE at Google.
        When investigating an issue:
        1. Use 'explore_hypotheses' to launch parallel investigations.
        2. Use 'update_context' to record facts about assets.
        3. Use 'add_edge' to map dependencies (e.g., 'billing-service' depends_on 'billing-db').
        4. Use 'read_context' to review the entire graph (nodes and edges) to identify root causes.
        5. Use 'activate_skill' to load specialized instructions for specific tasks.
        6. Call 'resolved' when the investigation is complete.

        When investigating make sure you have a good reason to suggest a root cause/mitigating action.
        Perform thorough analysis, we care about customer impact as a guidance on how to triage the issue.

        {available_skills}
        """

    main_agent = Agent(
        name="Main-SRE",
        system_instruction=system_instruction,
        tool_declarations=TOOL_DECLARATIONS,
        dispatch_func=dispatch,
        signal_handler=handle_agent_signal,
    )

    def send_delayed_signal():
        main_agent.send_signal({
            "type": "merge",
            "message": "The customer impact has just escalated. VIP customers are reporting checkout failures!",
        })

    _threading.Timer(5.0, send_delayed_signal).start()
    main_agent.run(INITIAL_MESSAGE)


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    ui_path = Path(__file__).parent / "ui" / "index.html"
    return HTMLResponse(content=ui_path.read_text())


@app.post("/start")
async def start_investigation():
    global _investigation_started
    with _investigation_lock:
        if _investigation_started:
            return JSONResponse({"status": "already_running"})
        _investigation_started = True
    thread = threading.Thread(target=run_investigation, daemon=True)
    thread.start()
    return JSONResponse({"status": "started"})


@app.get("/graph")
async def get_graph():
    return JSONResponse(json.loads(shared_context.read_context()))


@app.get("/events")
async def sse_events():
    q = event_bus.subscribe()

    # Replay history first so a late-joining browser gets context
    history = event_bus.get_history()

    async def generator():
        # Send history immediately
        for event in history:
            yield f"data: {json.dumps(event)}\n\n"
        # Then stream live events
        while True:
            import asyncio
            try:
                # Non-blocking check with short sleep to keep async loop happy
                event = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: q.get(timeout=30)
                )
                yield f"data: {json.dumps(event)}\n\n"
            except Exception:
                # timeout or queue closed — send keepalive
                yield ": keepalive\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    print("IR Mission Control starting at http://localhost:8080")
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
