"""
dental_ai/core/wiki_schema.py
===============================
YAML frontmatter, wikilink parsing, and wiki page metadata.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

from dental_ai.core.rag_config import (
    excluded_filenames,
    project_root,
    wiki_dir,
    wiki_system_files,
)

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_WIKILINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
_H1_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_NUM_PREFIX_RE = re.compile(r"^\d+_(.+)$")


class WikiPageType(str, Enum):
    ENTITY = "entity"
    CONCEPT = "concept"
    SOURCE = "source"
    SYNTHESIS = "synthesis"
    INDEX = "index"
    SCHEMA = "schema"


@dataclass
class WikiPage:
    path: Path
    rel_path: str
    title: str
    page_type: str
    term: str = ""
    sources: list[str] = field(default_factory=list)
    wikilinks: list[str] = field(default_factory=list)
    body: str = ""
    frontmatter: dict[str, Any] = field(default_factory=dict)
    has_frontmatter: bool = False


def resolve_page_title(meta: dict[str, Any], body: str, path: Path) -> str:
    """title → term → H1 → stem (strip numeric prefix)."""
    if meta.get("title"):
        return str(meta["title"]).strip()
    if meta.get("term"):
        return str(meta["term"]).strip()
    m = _H1_RE.search(body)
    if m:
        return m.group(1).strip()
    stem = path.stem
    m = _NUM_PREFIX_RE.match(stem)
    if m:
        return m.group(1).strip()
    return stem


def split_frontmatter(text: str) -> tuple[dict[str, Any], str, bool]:
    m = _FRONTMATTER_RE.match(text)
    if not m or yaml is None:
        return {}, text, False
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {}, text, False
    if not isinstance(meta, dict):
        return {}, text, False
    body = text[m.end():]
    return meta, body, True


def extract_wikilinks(text: str) -> list[str]:
    seen: set[str] = set()
    links: list[str] = []
    for m in _WIKILINK_RE.finditer(text):
        target = m.group(1).strip()
        if target and target not in seen:
            seen.add(target)
            links.append(target)
    return links


def parse_wiki_page(path: Path, project_root_path: Optional[Path] = None) -> WikiPage:
    text = path.read_text(encoding="utf-8")
    meta, body, has_fm = split_frontmatter(text)
    root = project_root_path or project_root()
    try:
        rel = str(path.resolve().relative_to(root))
    except ValueError:
        rel = str(path.resolve())

    title = resolve_page_title(meta, body, path)
    term = str(meta.get("term") or title).strip()
    page_type = str(meta.get("type") or meta.get("category") or "concept")
    sources = meta.get("sources") or []
    if isinstance(sources, str):
        sources = [sources]
    sources = [str(s) for s in sources]

    links = extract_wikilinks(body)
    if not links:
        links = extract_wikilinks(text)

    return WikiPage(
        path=path.resolve(),
        rel_path=rel,
        title=title,
        page_type=page_type,
        term=term,
        sources=sources,
        wikilinks=links,
        body=body.strip(),
        frontmatter=meta,
        has_frontmatter=has_fm,
    )


def is_system_wiki_file(path: Path) -> bool:
    return path.name in wiki_system_files()


def is_indexable_wiki_file(path: Path) -> bool:
    if path.name in excluded_filenames():
        return False
    if is_system_wiki_file(path):
        return path.name == "index.md"
    return True


def list_wiki_pages(include_system: bool = False) -> list[WikiPage]:
    wdir = wiki_dir()
    wdir.mkdir(parents=True, exist_ok=True)
    pages: list[WikiPage] = []
    for p in sorted(wdir.rglob("*.md")):
        if p.name in excluded_filenames():
            continue
        if is_system_wiki_file(p) and not include_system:
            if p.name != "index.md":
                continue
        pages.append(parse_wiki_page(p))
    return pages


def resolve_wikilink(target: str, pages: Optional[list[WikiPage]] = None) -> Optional[WikiPage]:
    pages = pages or list_wiki_pages(include_system=True)
    target_lower = target.lower().strip()
    for page in pages:
        if page.term.lower() == target_lower:
            return page
        if page.title.lower() == target_lower:
            return page
        if page.path.stem.lower() == target_lower:
            return page
        if page.path.name.lower() == f"{target_lower}.md":
            return page
    return None


def strip_frontmatter_for_chunking(text: str) -> str:
    _, body, _ = split_frontmatter(text)
    return body if body.strip() else text


def _excerpt_chars_key(stem: str) -> str:
    return f"{stem}_excerpt_chars"


def load_layer_excerpt(filename: str, max_chars: Optional[int] = None) -> str:
    """Load wiki layer file body (schema / purpose / index) for prompts."""
    from dental_ai.core.rag_config import load_rag_config

    cfg = load_rag_config()
    stem = Path(filename).stem
    default = 2000 if stem == "index" else 1500
    limit = max_chars or int(cfg.get(_excerpt_chars_key(stem), default))
    path = wiki_dir() / filename
    if not path.exists():
        return f"({filename} 없음)"
    text = path.read_text(encoding="utf-8")
    _, body, _ = split_frontmatter(text)
    content = (body or text).strip()
    return content[:limit]


def list_wiki_category_dirs() -> list[str]:
    """Top-level wiki folders used as domain categories (e.g. 교정/)."""
    wdir = wiki_dir()
    if not wdir.is_dir():
        return []
    skip = {"sources", "entities", "concepts", "__pycache__"}
    return sorted(
        p.name for p in wdir.iterdir()
        if p.is_dir() and p.name not in skip
    )


def build_ingest_layer_context() -> dict[str, str]:
    """3-Layer context for wiki ingest prompts (index + schema + purpose)."""
    categories = list_wiki_category_dirs()
    cat_line = ", ".join(categories) if categories else "(아직 없음 — concepts/ 또는 도메인 폴더 생성)"
    return {
        "index_excerpt": load_layer_excerpt("index.md"),
        "schema_excerpt": load_layer_excerpt("schema.md"),
        "purpose_excerpt": load_layer_excerpt("purpose.md"),
        "wiki_categories": cat_line,
    }


def build_rag_system_prompt(base_prompt: str) -> str:
    """Augment RAG system prompt with purpose + schema layer excerpts."""
    from dental_ai.core.rag_config import load_rag_config

    cfg = load_rag_config()
    if not cfg.get("inject_schema_in_rag", True):
        return base_prompt
    purpose = load_layer_excerpt(
        "purpose.md",
        int(cfg.get("purpose_excerpt_chars_rag", 1000)),
    )
    schema = load_layer_excerpt(
        "schema.md",
        int(cfg.get("schema_excerpt_chars_rag", 600)),
    )
    return (
        f"{base_prompt.rstrip()}\n\n"
        f"## 위키 목적 (purpose)\n{purpose}\n\n"
        f"## 위키 스키마 요약\n{schema}"
    )
