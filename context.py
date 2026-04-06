import threading
import json
from event_bus import event_bus

class ContextGraph:
    def __init__(self):
        self._lock = threading.Lock()
        self._nodes = {}  # asset_name -> { "facts": [], "metadata": {} }
        self._edges = []  # list of { "source": str, "target": str, "type": str }

    def add_node(self, asset: str, metadata: dict = None) -> str:
        with self._lock:
            if asset not in self._nodes:
                self._nodes[asset] = {"facts": [], "metadata": metadata or {}}
                return f"Node '{asset}' created."
            return f"Node '{asset}' already exists."

    def update_context(self, asset: str, fact: str) -> str:
        with self._lock:
            is_new = asset not in self._nodes
            if is_new:
                self._nodes[asset] = {"facts": [], "metadata": {}}
            self._nodes[asset]["facts"].append(fact)
        if is_new:
            event_bus.emit("context_node", {"asset": asset})
        event_bus.emit("context_fact", {"asset": asset, "fact": fact})
        return f"Added fact to '{asset}'."

    def add_edge(self, source: str, target: str, relationship: str) -> str:
        with self._lock:
            if source not in self._nodes:
                self._nodes[source] = {"facts": [], "metadata": {}}
            if target not in self._nodes:
                self._nodes[target] = {"facts": [], "metadata": {}}
            edge = {"source": source, "target": target, "type": relationship}
            if edge not in self._edges:
                self._edges.append(edge)
                is_new = True
            else:
                is_new = False
        if is_new:
            event_bus.emit("context_edge", {"source": source, "target": target, "relationship": relationship})
            return f"Edge created: {source} --[{relationship}]--> {target}"
        return "Edge already exists."

    def read_context(self) -> str:
        with self._lock:
            return json.dumps({
                "nodes": self._nodes,
                "edges": self._edges
            }, indent=2)

shared_context = ContextGraph()
