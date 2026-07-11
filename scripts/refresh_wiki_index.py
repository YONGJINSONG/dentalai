#!/usr/bin/env python3
"""Rebuild wiki/index.md from all wiki pages."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh wiki/index.md")
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Deterministic rebuild only (no Ollama enrichment)",
    )
    args = parser.parse_args()

    from dental_ai.core.wiki_index import collect_index_entries, refresh_index

    entries = collect_index_entries()
    print(f"Pages to catalog: {len(entries)}")

    path = refresh_index(enrich=not args.no_llm)
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
