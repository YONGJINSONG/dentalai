"""
dental_ai/core/rag_config.py
==============================
Load RAG paths and tuning from config/rag.yaml.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG = _PROJECT_ROOT / "config" / "rag.yaml"


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    if yaml is None:
        raise RuntimeError("PyYAML required for config/rag.yaml")
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=1)
def load_rag_config(config_path: str | None = None) -> dict[str, Any]:
    path = Path(config_path) if config_path else _DEFAULT_CONFIG
    cfg = _load_yaml(path)
    defaults = {
        "corpus_dir": "data/rag_corpus",
        "inbox_dir": "data/rag_corpus/inbox",
        "index_dir": "data/rag_index",
        "wiki_subdir": "wiki",
        "sources_subdir": "sources",
        "auto_load_on_startup": True,
        "auto_reindex_on_startup": False,
        "auto_wiki_ingest_on_upload": True,
        "wiki_mode": "incremental",
        "chunk_size": 400,
        "chunk_overlap": 80,
        "top_k": 8,
        "supported_extensions": [".pdf", ".md"],
        "exclude_files": ["README.md"],
        "wiki_page_types": ["entity", "concept", "source", "synthesis", "index"],
        "wiki_system_files": ["index.md", "log.md", "schema.md", "purpose.md"],
        "ingest_cache_dir": "data/wiki_ingest_cache",
        "graph_dir": "data/wiki_graph",
        "retrieval_token_weight": 1.0,
        "retrieval_vector_weight": 2.0,
        "retrieval_graph_weight": 1.5,
        "retrieval_graph_hops": 2,
        "retrieval_title_token_bonus": 10.0,
        "retrieval_exact_match_bonus": 50.0,
        "retrieval_phrase_match_bonus": 25.0,
        "retrieval_section_bonus": 8.0,
        "retrieval_candidate_multiplier": 5,
        "context_budget_chars": 8000,
        "index_excerpt_chars": 2000,
        "schema_excerpt_chars": 2500,
        "purpose_excerpt_chars": 1500,
        "schema_excerpt_chars_rag": 600,
        "purpose_excerpt_chars_rag": 1000,
        "inject_schema_in_rag": True,
        "wiki_first_enabled": True,
        "retrieval_index_weight": 3.0,
        "retrieval_index_match_score": 80.0,
        "sources_immutable": True,
        "auto_enrich_index": True,
        "index_desc_batch_size": 40,
        "index_desc_max_batches": 25,
        "enrich_index_on_reindex": True,
    }
    merged = {**defaults, **cfg}
    return merged


def project_root() -> Path:
    return _PROJECT_ROOT


def resolve_path(rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    return _PROJECT_ROOT / p


def corpus_dir() -> Path:
    return resolve_path(load_rag_config()["corpus_dir"])


def inbox_dir() -> Path:
    return resolve_path(load_rag_config()["inbox_dir"])


def index_dir() -> Path:
    return resolve_path(load_rag_config()["index_dir"])


def manifest_path() -> Path:
    return index_dir() / "manifest.json"


def faiss_path() -> Path:
    return index_dir() / "index.faiss"


def chunks_path() -> Path:
    return index_dir() / "chunks.json"


def embeddings_path() -> Path:
    return index_dir() / "embeddings.npy"


def wiki_dir() -> Path:
    return corpus_dir() / load_rag_config()["wiki_subdir"]


def supported_extensions() -> list[str]:
    exts = load_rag_config().get("supported_extensions", [".pdf", ".md"])
    return [e.lower() if e.startswith(".") else f".{e.lower()}" for e in exts]


def excluded_filenames() -> set[str]:
    return set(load_rag_config().get("exclude_files", ["README.md"]))


def sources_dir() -> Path:
    return corpus_dir() / load_rag_config()["sources_subdir"]


def ingest_cache_dir() -> Path:
    return resolve_path(load_rag_config()["ingest_cache_dir"])


def graph_dir() -> Path:
    return resolve_path(load_rag_config()["graph_dir"])


def wiki_system_files() -> set[str]:
    return set(load_rag_config().get("wiki_system_files", []))


def wiki_page_types() -> list[str]:
    return list(load_rag_config().get("wiki_page_types", []))
