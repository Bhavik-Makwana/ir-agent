import threading
import json
from event_bus import event_bus


class ContextGraph:
    def __init__(self):
        self._lock = threading.Lock()
        self._nodes = {}   # asset_name -> { "facts": [], "metadata": {} }
        self._edges = []   # list of { "source": str, "target": str, "type": str }
        self.has_findings = False
        self.findings: dict | None = None  # final accepted report

    # ------------------------------------------------------------------
    # Mutation helpers
    # ------------------------------------------------------------------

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
            for svc in (source, target):
                if svc not in self._nodes:
                    self._nodes[svc] = {"facts": [], "metadata": {}}
            edge = {"source": source, "target": target, "type": relationship}
            if edge in self._edges:
                return "Edge already exists."
            self._edges.append(edge)
        event_bus.emit("context_edge", {"source": source, "target": target, "relationship": relationship})
        return f"Edge created: {source} --[{relationship}]--> {target}"

    def read_context(self) -> str:
        with self._lock:
            return json.dumps({"nodes": self._nodes, "edges": self._edges}, indent=2)

    # ------------------------------------------------------------------
    # Resolution
    # ------------------------------------------------------------------

    def set_findings(self, findings: dict):
        with self._lock:
            self.has_findings = True
            self.findings = findings
        event_bus.emit("findings_submitted", {"findings": findings})

    def reset(self):
        """Full reset — used between investigation runs."""
        with self._lock:
            self._nodes = {}
            self._edges = []
            self.has_findings = False
            self.findings = None


shared_context = ContextGraph()
