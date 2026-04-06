import queue
import threading
import json
from pathlib import Path
from datetime import datetime, timezone


class EventBus:
    def __init__(self):
        self._subscribers: list[queue.Queue] = []
        self._lock = threading.Lock()
        self._history: list[dict] = []

    def emit(self, event_type: str, data: dict):
        event = {
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        with self._lock:
            self._history.append(event)
            targets = list(self._subscribers)
        for q in targets:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue):
        with self._lock:
            try:
                self._subscribers.remove(q)
            except ValueError:
                pass

    def get_history(self) -> list[dict]:
        with self._lock:
            return list(self._history)

    def save(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            history = list(self._history)
        path.write_text(json.dumps(history, indent=2))


event_bus = EventBus()
