import asyncio
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

from event_bus import event_bus
from context import shared_context
from investigation import run_investigation
from simulation import set_scenario, SCENARIOS

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

RUNS_DIR = Path(__file__).parent / "runs"
RUNS_DIR.mkdir(exist_ok=True)

_investigation_lock = threading.Lock()
_investigation_running = False


def _save_run():
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")
    event_bus.save(RUNS_DIR / f"{ts}.json")


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    return HTMLResponse(content=(Path(__file__).parent / "ui" / "index.html").read_text())


@app.post("/start")
async def start_investigation(scenario: str = "db_connection_exhaustion"):
    global _investigation_running

    if scenario not in SCENARIOS:
        raise HTTPException(status_code=400, detail=f"Unknown scenario. Available: {list(SCENARIOS)}")

    with _investigation_lock:
        if _investigation_running:
            return JSONResponse({"status": "already_running"})
        _investigation_running = True

    set_scenario(scenario)

    def _run():
        global _investigation_running
        try:
            run_investigation(on_complete=lambda _: _save_run())
        finally:
            with _investigation_lock:
                _investigation_running = False

    threading.Thread(target=_run, daemon=True).start()
    return JSONResponse({"status": "started", "scenario": scenario})


@app.get("/status")
async def get_status():
    return JSONResponse({
        "running": _investigation_running,
        "has_findings": shared_context.has_findings,
        "findings": shared_context.findings,
    })


@app.get("/graph")
async def get_graph():
    return JSONResponse(json.loads(shared_context.read_context()))


@app.get("/scenarios")
async def list_scenarios():
    return JSONResponse([
        {"name": s.name, "description": s.description}
        for s in SCENARIOS.values()
    ])


@app.get("/runs")
async def list_runs():
    runs = sorted([f.name for f in RUNS_DIR.glob("*.json")], reverse=True)
    return JSONResponse(runs)


@app.get("/runs/{name}")
async def get_run(name: str):
    path = RUNS_DIR / name
    if not path.exists() or path.suffix != ".json":
        raise HTTPException(status_code=404, detail="Run not found")
    return JSONResponse(json.loads(path.read_text()))


@app.get("/events")
async def sse_events():
    q = event_bus.subscribe()
    history = event_bus.get_history()

    async def generator():
        for event in history:
            yield f"data: {json.dumps(event)}\n\n"
        loop = asyncio.get_running_loop()
        while True:
            try:
                event = await loop.run_in_executor(None, lambda: q.get(timeout=30))
                yield f"data: {json.dumps(event)}\n\n"
            except Exception:
                yield ": keepalive\n\n"

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    print("IR Mission Control → http://localhost:8080")
    uvicorn.run(app, host="0.0.0.0", port=8080, log_level="warning")
