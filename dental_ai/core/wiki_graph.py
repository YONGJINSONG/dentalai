"""
dental_ai/core/wiki_graph.py
==============================
4-signal knowledge graph + Louvain communities.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import networkx as nx

from dental_ai.core.rag_config import graph_dir, project_root
from dental_ai.core.wiki_schema import WikiPage, list_wiki_pages, resolve_wikilink

try:
    import community as community_louvain
except ImportError:
    community_louvain = None  # type: ignore[assignment]

WEIGHT_DIRECT = 3.0
WEIGHT_SOURCE = 4.0
WEIGHT_ADAMIC = 1.5
WEIGHT_TYPE = 1.0


def _node_id(page: WikiPage) -> str:
    return page.rel_path


def build_network(pages: Optional[list[WikiPage]] = None) -> nx.Graph:
    pages = pages or list_wiki_pages(include_system=True)
    g = nx.Graph()
    by_id = {_node_id(p): p for p in pages}

    for page in pages:
        nid = _node_id(page)
        g.add_node(
            nid,
            title=page.title,
            type=page.page_type,
            path=str(page.path),
        )

    for page in pages:
        src = _node_id(page)
        for link in page.wikilinks:
            target = resolve_wikilink(link, pages)
            if target:
                tgt = _node_id(target)
                w = g.edges[src, tgt]["weight"] if g.has_edge(src, tgt) else 0.0
                g.add_edge(src, tgt, weight=w + WEIGHT_DIRECT, signals=["direct"])

    for i, p1 in enumerate(pages):
        for p2 in pages[i + 1:]:
            s1, s2 = set(p1.sources), set(p2.sources)
            if s1 & s2:
                n1, n2 = _node_id(p1), _node_id(p2)
                w = g.edges[n1, n2]["weight"] if g.has_edge(n1, n2) else 0.0
                g.add_edge(n1, n2, weight=w + WEIGHT_SOURCE, signals=["source"])

    for i, p1 in enumerate(pages):
        for p2 in pages[i + 1:]:
            if p1.page_type == p2.page_type and p1.page_type != "index":
                n1, n2 = _node_id(p1), _node_id(p2)
                if not g.has_edge(n1, n2):
                    g.add_edge(n1, n2, weight=WEIGHT_TYPE, signals=["type"])

    # Adamic-Adar on direct link skeleton
    link_g = nx.Graph()
    for page in pages:
        src = _node_id(page)
        link_g.add_node(src)
        for link in page.wikilinks:
            target = resolve_wikilink(link, pages)
            if target:
                link_g.add_edge(src, _node_id(target))

    for n1 in link_g.nodes():
        for n2 in link_g.nodes():
            if n1 >= n2:
                continue
            common = list(nx.common_neighbors(link_g, n1, n2))
            if not common:
                continue
            aa = sum(1.0 / math.log(max(link_g.degree(c), 2)) for c in common)
            w = g.edges[n1, n2]["weight"] if g.has_edge(n1, n2) else 0.0
            g.add_edge(n1, n2, weight=w + WEIGHT_ADAMIC * aa, signals=["adamic"])

    return g


def detect_communities(g: nx.Graph) -> dict[str, int]:
    if community_louvain is None or g.number_of_nodes() == 0:
        return {n: 0 for n in g.nodes()}
    return community_louvain.best_partition(g, weight="weight")


def graph_insights(g: nx.Graph, communities: dict[str, int]) -> dict[str, Any]:
    orphans = [n for n in g.nodes() if g.degree(n) <= 1 and g.nodes[n].get("type") != "index"]
    sparse: list[dict] = []
    by_comm: dict[int, list[str]] = {}
    for n, c in communities.items():
        by_comm.setdefault(c, []).append(n)

    for cid, members in by_comm.items():
        if len(members) < 3:
            continue
        sub = g.subgraph(members)
        possible = len(members) * (len(members) - 1) / 2
        cohesion = sub.number_of_edges() / possible if possible else 0.0
        if cohesion < 0.15:
            sparse.append({"community": cid, "size": len(members), "cohesion": round(cohesion, 3)})

    bridges: list[str] = []
    for n in g.nodes():
        comms = {communities.get(nb, -1) for nb in g.neighbors(n)}
        comms.discard(communities.get(n, -1))
        if len(comms) >= 2:
            bridges.append(n)

    return {
        "orphans": orphans,
        "sparse_communities": sparse,
        "bridge_nodes": bridges,
    }


def rebuild_wiki_graph() -> dict[str, Any]:
    pages = list_wiki_pages(include_system=True)
    g = build_network(pages)
    communities = detect_communities(g)

    nodes = []
    for n in g.nodes():
        nodes.append({
            "id": n,
            "title": g.nodes[n].get("title", n),
            "type": g.nodes[n].get("type", "concept"),
            "community": communities.get(n, 0),
            "degree": g.degree(n),
        })

    edges = []
    for u, v, data in g.edges(data=True):
        edges.append({
            "source": u,
            "target": v,
            "weight": round(float(data.get("weight", 1.0)), 3),
        })

    insights = graph_insights(g, communities)
    payload = {
        "version": 1,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "nodes": nodes,
        "edges": edges,
        "communities": {str(k): v for k, v in communities.items()},
        "insights": insights,
    }

    out = graph_dir()
    out.mkdir(parents=True, exist_ok=True)
    (out / "graph.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    comm_summary = {}
    for n, c in communities.items():
        comm_summary.setdefault(str(c), []).append(n)
    (out / "communities.json").write_text(
        json.dumps(comm_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return payload


def load_wiki_graph() -> Optional[dict[str, Any]]:
    path = graph_dir() / "graph.json"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def expand_neighbors(
    seed_ids: list[str],
    hops: int = 2,
    graph_data: Optional[dict[str, Any]] = None,
) -> dict[str, float]:
    graph_data = graph_data or load_wiki_graph()
    if not graph_data:
        return {}

    adj: dict[str, list[tuple[str, float]]] = {}
    for e in graph_data.get("edges", []):
        s, t, w = e["source"], e["target"], float(e.get("weight", 1.0))
        adj.setdefault(s, []).append((t, w))
        adj.setdefault(t, []).append((s, w))

    scores: dict[str, float] = {}
    frontier = {sid: 1.0 for sid in seed_ids}
    for hop in range(hops):
        nxt: dict[str, float] = {}
        decay = 0.6 ** (hop + 1)
        for node, base in frontier.items():
            for nb, w in adj.get(node, []):
                sc = base * w * decay
                if sc > scores.get(nb, 0):
                    scores[nb] = sc
                if nb not in frontier:
                    nxt[nb] = max(nxt.get(nb, 0), sc)
        frontier = nxt
    return scores
