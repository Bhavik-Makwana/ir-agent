import threading
import json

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
            if asset not in self._nodes:
                self._nodes[asset] = {"facts": [], "metadata": {}}
            self._nodes[asset]["facts"].append(fact)
            return f"Added fact to '{asset}'."

    def add_edge(self, source: str, target: str, relationship: str) -> str:
        with self._lock:
            # Ensure nodes exist
            if source not in self._nodes: self._nodes[source] = {"facts": [], "metadata": {}}
            if target not in self._nodes: self._nodes[target] = {"facts": [], "metadata": {}}
            
            edge = {"source": source, "target": target, "type": relationship}
            if edge not in self._edges:
                self._edges.append(edge)
                return f"Edge created: {source} --[{relationship}]--> {target}"
            return "Edge already exists."

    def read_context(self) -> str:
        with self._lock:
            return json.dumps({
                "nodes": self._nodes,
                "edges": self._edges
            }, indent=2)

shared_context = ContextGraph()
