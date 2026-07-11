#!/usr/bin/env python3
"""Quick retrieval smoke test."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dental_ai.core.rag_store import load_index
from dental_ai.core.wiki_retrieval import build_context, multi_phase_retrieve
from dental_ai.workers.threads import get_embed_model


def main() -> int:
    data = load_index()
    if not data:
        print("No index loaded")
        return 1
    emb = get_embed_model()
    enc = lambda t: emb.encode(t, show_progress_bar=False)

    for q in ("메탈 브라켓 설명", "메탈 브라켓"):
        ranked = multi_phase_retrieve(q, data, enc, top_k=5)
        ctx, _meta, conf = build_context(q, data, enc, top_k=5)
        print("===", q, "===")
        print("conf", round(conf, 1))
        for idx, sc, ph in ranked[:3]:
            m = data["metadata"][idx]
            term = m.get("term", m.get("title", "?"))
            print(f"  {sc:.1f} [{ph}] term={term} section={m.get('section', '?')}")
        print("ctx has metal bracket:", "메탈 브라켓" in ctx)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
