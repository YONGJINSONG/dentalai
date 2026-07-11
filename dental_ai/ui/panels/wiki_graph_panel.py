"""
dental_ai/ui/panels/wiki_graph_panel.py
=========================================
Knowledge graph visualization panel.
"""

from __future__ import annotations

import json
from typing import Optional

from PyQt6.QtWidgets import QComboBox, QLabel, QVBoxLayout, QWidget

from dental_ai.core.constants import BORDER, MUTED, SURFACE
from dental_ai.core.i18n import tr
from dental_ai.core.utils import heading_label
from dental_ai.core.wiki_graph import load_wiki_graph, rebuild_wiki_graph

try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    _HAS_WEBENGINE = True
except ImportError:
    _HAS_WEBENGINE = False

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import networkx as nx


def _graph_html(graph_data: dict) -> str:
    nodes = [
        {
            "id": n["id"],
            "label": n.get("title", n["id"])[:24],
            "group": n.get("community", 0),
        }
        for n in graph_data.get("nodes", [])
    ]
    edges = [
        {"from": e["source"], "to": e["target"], "value": e.get("weight", 1)}
        for e in graph_data.get("edges", [])
    ]
    payload = json.dumps({"nodes": nodes, "edges": edges}, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html><head>
<script src="https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"></script>
<style>html,body,#g{{margin:0;height:100%;width:100%;background:#f8fafc;}}</style>
</head><body><div id="g"></div>
<script>
const data = {payload};
const nodes = new vis.DataSet(data.nodes);
const edges = new vis.DataSet(data.edges);
const network = new vis.Network(document.getElementById('g'), {{nodes, edges}}, {{
  physics: {{ stabilization: true }},
  nodes: {{ shape: 'dot', size: 14, font: {{ size: 11 }} }},
  edges: {{ smooth: true }}
}});
network.on('click', function(params) {{
  if (params.nodes.length) {{
    document.title = 'NODE:' + params.nodes[0];
  }}
}});
</script></body></html>"""


class WikiGraphPanel(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._graph_data: dict = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)

        lay.addWidget(heading_label(tr("wiki.graph_title")))
        self.insight_lbl = QLabel("")
        self.insight_lbl.setWordWrap(True)
        self.insight_lbl.setStyleSheet(f"color:{MUTED};font-size:12px;")
        lay.addWidget(self.insight_lbl)

        self.node_combo = QComboBox()
        self.node_combo.setPlaceholderText(tr("wiki.graph_select_node"))
        self.node_combo.currentIndexChanged.connect(self._on_node_selected)
        lay.addWidget(self.node_combo)

        self.path_lbl = QLabel("")
        self.path_lbl.setWordWrap(True)
        self.path_lbl.setStyleSheet(f"color:{MUTED};font-size:12px;")
        lay.addWidget(self.path_lbl)

        self._canvas: Optional[FigureCanvas] = None
        self._web: Optional[QWebEngineView] = None

        container = QWidget()
        container.setStyleSheet(
            f"background:{SURFACE};border:1px solid {BORDER};border-radius:8px;"
        )
        self._container_lay = QVBoxLayout(container)
        lay.addWidget(container, stretch=1)

        self.refresh()

    def refresh(self) -> None:
        data = load_wiki_graph()
        if data is None:
            try:
                data = rebuild_wiki_graph()
            except Exception:
                data = {"nodes": [], "edges": [], "insights": {}}

        self._graph_data = data
        self._populate_node_combo(data)

        insights = data.get("insights", {})
        orphans = len(insights.get("orphans", []))
        sparse = len(insights.get("sparse_communities", []))
        bridges = len(insights.get("bridge_nodes", []))
        self.insight_lbl.setText(
            tr(
                "wiki.graph_insights",
                nodes=len(data.get("nodes", [])),
                edges=len(data.get("edges", [])),
                orphans=orphans,
                sparse=sparse,
                bridges=bridges,
            )
        )

        while self._container_lay.count():
            w = self._container_lay.takeAt(0).widget()
            if w:
                w.deleteLater()

        if _HAS_WEBENGINE and data.get("nodes"):
            self._web = QWebEngineView()
            self._web.setHtml(_graph_html(data))
            self._web.titleChanged.connect(self._on_web_title_changed)
            self._container_lay.addWidget(self._web)
        else:
            self._render_matplotlib(data)

    def _populate_node_combo(self, data: dict) -> None:
        self.node_combo.blockSignals(True)
        self.node_combo.clear()
        for n in sorted(data.get("nodes", []), key=lambda x: x.get("title", x["id"])):
            label = n.get("title", n["id"])
            self.node_combo.addItem(label, n["id"])
        self.node_combo.blockSignals(False)
        self.path_lbl.setText("")

    def _on_node_selected(self, index: int) -> None:
        if index < 0:
            return
        node_id = self.node_combo.itemData(index)
        if node_id:
            self.path_lbl.setText(tr("wiki.graph_node_path", path=node_id))

    def _on_web_title_changed(self, title: str) -> None:
        if not title.startswith("NODE:"):
            return
        node_id = title[5:]
        idx = self.node_combo.findData(node_id)
        if idx >= 0:
            self.node_combo.setCurrentIndex(idx)

    def _render_matplotlib(self, data: dict) -> None:
        g = nx.Graph()
        for n in data.get("nodes", []):
            g.add_node(n["id"], title=n.get("title", n["id"]))
        for e in data.get("edges", []):
            g.add_edge(e["source"], e["target"], weight=e.get("weight", 1))

        fig = Figure(figsize=(8, 5), facecolor="#f8fafc")
        ax = fig.add_subplot(111)
        if g.number_of_nodes() > 0:
            pos = nx.spring_layout(g, seed=42, k=1.2)
            nx.draw_networkx_nodes(g, pos, ax=ax, node_size=300, node_color="#0d9488")
            nx.draw_networkx_edges(g, pos, ax=ax, alpha=0.4)
            labels = {n: g.nodes[n].get("title", n)[:12] for n in g.nodes()}
            nx.draw_networkx_labels(g, pos, labels, ax=ax, font_size=7)
        ax.axis("off")
        self._canvas = FigureCanvas(fig)
        self._container_lay.addWidget(self._canvas)
