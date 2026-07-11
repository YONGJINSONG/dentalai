"""
dental_ai/core/wiki_index.py
==============================
Build and LLM-enrich wiki/index.md from all wiki pages.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional

import ollama
import yaml

from dental_ai.core.constants import GENERAL_MODEL
from dental_ai.core.rag_config import load_rag_config, project_root, wiki_dir
from dental_ai.core.wiki_schema import (
    WikiPage,
    build_ingest_layer_context,
    is_system_wiki_file,
    list_wiki_pages,
    split_frontmatter,
)

_PROMPTS_PATH = project_root() / "config" / "wiki_ingest_prompts.yaml"
_INDEX_LINE_RE = re.compile(
    r"^-\s+\[\[([^\]|]+)(?:\|([^\]]+))?\]\]\s*(?:[—–-]\s*(.*))?$"
)
_ONE_LINE_SECTION_RE = re.compile(
    r"^##\s+한\s*줄\s*설명\s*$", re.MULTILINE | re.IGNORECASE
)
_NUM_PREFIX_RE = re.compile(r"^\d+_(.+)$")


@dataclass
class IndexEntry:
    page: WikiPage
    link: str
    description: str
    section: str


def _load_prompts() -> dict[str, str]:
    if not _PROMPTS_PATH.exists():
        return {}
    with _PROMPTS_PATH.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def _wikilink_target(page: WikiPage) -> str:
    return (page.term or page.title or page.path.stem).strip()


def _page_section(page: WikiPage) -> str:
    category = str(page.frontmatter.get("category") or "").strip()
    if category:
        return category
    rel = page.path.relative_to(wiki_dir())
    if len(rel.parts) > 1:
        return rel.parts[0]
    ptype = (page.page_type or "").lower()
    if ptype == "source":
        return "Sources"
    if ptype == "entity":
        return "Entities"
    if ptype == "concept":
        return "Concepts"
    return "기타"


def _extract_body_summary(page: WikiPage) -> str:
    body = page.body
    m = _ONE_LINE_SECTION_RE.search(body)
    if m:
        rest = body[m.end():].lstrip()
        line = rest.split("\n", 1)[0].strip()
        if line:
            return line
    for line in body.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and not s.startswith("-"):
            return s[:120]
    return ""


def parse_existing_index_descriptions(text: str) -> dict[str, str]:
    """Map wikilink target (lower) -> description from current index.md."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        m = _INDEX_LINE_RE.match(line.strip())
        if not m:
            continue
        target, _alias, desc = m.group(1), m.group(2), (m.group(3) or "").strip()
        if desc:
            out[target.lower()] = desc
    return out


def collect_index_entries() -> list[IndexEntry]:
    existing: dict[str, str] = {}
    idx_path = wiki_dir() / "index.md"
    if idx_path.exists():
        existing = parse_existing_index_descriptions(idx_path.read_text(encoding="utf-8"))

    entries: list[IndexEntry] = []
    for page in list_wiki_pages():
        if is_system_wiki_file(page.path) and page.path.name != "index.md":
            continue
        if page.path.name == "index.md":
            continue

        link = _wikilink_target(page)
        desc = (
            existing.get(link.lower())
            or existing.get(page.path.stem.lower())
            or _extract_body_summary(page)
        )
        entries.append(
            IndexEntry(
                page=page,
                link=link,
                description=desc,
                section=_page_section(page),
            )
        )

    entries.sort(key=lambda e: (e.section, e.link))
    return entries


def _group_entries(entries: list[IndexEntry]) -> dict[str, list[IndexEntry]]:
    grouped: dict[str, list[IndexEntry]] = defaultdict(list)
    for e in entries:
        grouped[e.section].append(e)
    return dict(grouped)


def _section_sort_key(name: str) -> tuple[int, str]:
    order = {
        "Concepts": 0,
        "Sources": 1,
        "Entities": 2,
        "기타": 99,
    }
    return (order.get(name, 10), name)


def render_index_markdown(
    grouped: dict[str, list[IndexEntry]],
    intro: str = "",
    section_blurbs: Optional[dict[str, str]] = None,
) -> str:
    today = date.today().isoformat()
    blurbs = section_blurbs or {}
    lines = [
        "---",
        "type: index",
        "title: 위키 인덱스",
        f'updated: "{today}"',
        "---",
        "",
        "# 위키 인덱스",
        "",
        intro.strip() or "치과 클리닉 지식 위키 카탈로그입니다. 항목을 클릭하면 상세 페이지로 이동합니다.",
        "",
    ]

    for section in sorted(grouped.keys(), key=_section_sort_key):
        items = grouped[section]
        lines.append(f"## {section}")
        if blurbs.get(section):
            lines.append("")
            lines.append(blurbs[section].strip())
        lines.append("")
        lines.append(f"*{len(items)}개 항목*")
        lines.append("")
        for e in items:
            desc = e.description.strip() or "상세 페이지 참고"
            lines.append(f"- [[{e.link}]] — {desc}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _entries_needing_descriptions(entries: list[IndexEntry]) -> list[IndexEntry]:
    return [e for e in entries if not e.description.strip()]


def _ollama_text(system: str, user: str) -> str:
    resp = ollama.chat(
        model=GENERAL_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return resp["message"]["content"].strip()


def _ollama_json(system: str, user: str) -> dict[str, Any]:
    text = _ollama_text(system, user)
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _batch_generate_descriptions(
    batch: list[IndexEntry],
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
) -> dict[str, str]:
    if not batch:
        return {}

    prompts = _load_prompts()
    layer = build_ingest_layer_context()
    lines = []
    for e in batch:
        excerpt = _extract_body_summary(e.page) or e.page.body[:200].replace("\n", " ")
        lines.append(
            f"- key: {e.link} | path: {e.page.path.relative_to(wiki_dir()).as_posix()} "
            f"| type: {e.page.page_type} | excerpt: {excerpt[:180]}"
        )

    user = prompts.get("index_desc_user", "").format(
        purpose_excerpt=layer["purpose_excerpt"][:800],
        page_batch="\n".join(lines),
    )
    system = prompts.get(
        "index_desc_system",
        "JSON만 출력하세요. key는 wikilink 이름, value는 25자 이내 한국어 한 줄 설명.",
    )
    data = _ollama_json(system, user)
    out: dict[str, str] = {}
    for key, val in data.items():
        if isinstance(val, str) and val.strip():
            out[str(key).strip()] = val.strip()
    return out


def enrich_descriptions_with_llm(
    entries: list[IndexEntry],
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
) -> None:
    cfg = load_rag_config()
    if not cfg.get("auto_enrich_index", True):
        return

    pending = _entries_needing_descriptions(entries)
    if not pending:
        return

    batch_size = int(cfg.get("index_desc_batch_size", 40))
    max_batches = int(cfg.get("index_desc_max_batches", 20))
    batches = [
        pending[i: i + batch_size]
        for i in range(0, min(len(pending), batch_size * max_batches), batch_size)
    ]
    total = len(batches)

    for i, batch in enumerate(batches, start=1):
        if progress_cb:
            progress_cb(f"index descriptions ({i}/{total})", i, total)
        generated = _batch_generate_descriptions(batch, progress_cb)
        for e in batch:
            desc = generated.get(e.link) or generated.get(e.page.path.stem)
            if not desc:
                stem = e.page.path.stem
                m = _NUM_PREFIX_RE.match(stem)
                if m:
                    desc = generated.get(m.group(1))
            if desc:
                e.description = desc


def enrich_structure_with_llm(
    grouped: dict[str, list[IndexEntry]],
) -> tuple[str, dict[str, str]]:
    """Return (intro, section_blurbs) from LLM."""
    cfg = load_rag_config()
    if not cfg.get("auto_enrich_index", True):
        return "", {}

    prompts = _load_prompts()
    layer = build_ingest_layer_context()
    summary_lines = []
    for section, items in sorted(grouped.items(), key=lambda x: _section_sort_key(x[0])):
        samples = ", ".join(e.link for e in items[:5])
        more = f" 외 {len(items) - 5}개" if len(items) > 5 else ""
        summary_lines.append(f"- {section}: {len(items)}개 (예: {samples}{more})")

    idx_path = wiki_dir() / "index.md"
    current = ""
    if idx_path.exists():
        _, body, _ = split_frontmatter(idx_path.read_text(encoding="utf-8"))
        current = body[: int(cfg.get("index_excerpt_chars", 2000))]

    user = prompts.get("index_structure_user", "").format(
        purpose_excerpt=layer["purpose_excerpt"][:1000],
        schema_excerpt=layer["schema_excerpt"][:800],
        current_index=current or "(없음)",
        section_summary="\n".join(summary_lines),
        page_count=sum(len(v) for v in grouped.values()),
    )
    system = prompts.get(
        "index_structure_system",
        "JSON만 출력하세요.",
    )
    data = _ollama_json(system, user)
    intro = str(data.get("intro", "")).strip()
    blurbs: dict[str, str] = {}
    for section, items in grouped.items():
        raw = data.get("sections", {}).get(section) if isinstance(data.get("sections"), dict) else None
        if isinstance(raw, str) and raw.strip():
            blurbs[section] = raw.strip()
    if not intro and isinstance(data.get("intro"), str):
        intro = data["intro"]
    return intro, blurbs


def refresh_index(
    enrich: bool = True,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
) -> Path:
    """
    Rebuild wiki/index.md from all pages.
    Deterministic listing + optional LLM structure/description enrichment.
    """
    entries = collect_index_entries()
    if enrich:
        enrich_descriptions_with_llm(entries, progress_cb=progress_cb)

    grouped = _group_entries(entries)
    intro, blurbs = ("", {})
    if enrich:
        if progress_cb:
            progress_cb("index structure", 1, 1)
        intro, blurbs = enrich_structure_with_llm(grouped)

    content = render_index_markdown(grouped, intro=intro, section_blurbs=blurbs)
    idx_path = wiki_dir() / "index.md"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(content, encoding="utf-8")

    from dental_ai.core.wiki_ingest import append_log

    append_log("index_refresh", [idx_path.name, f"{len(entries)} pages"])
    return idx_path


def append_pages_to_index(written: list[Path]) -> None:
    """Lightweight append for single-file ingest; full rebuild uses refresh_index."""
    if not written:
        return
    idx_path = wiki_dir() / "index.md"
    lines: list[str] = []
    if idx_path.exists():
        lines = idx_path.read_text(encoding="utf-8").splitlines()
    existing = set(lines)
    pages = {p.path.resolve(): p for p in list_wiki_pages()}

    for path in written:
        page = pages.get(path.resolve())
        if not page:
            continue
        section = _page_section(page)
        header = f"## {section}"
        if header not in existing:
            lines.extend(["", header, ""])
            existing.add(header)
        link = _wikilink_target(page)
        desc = _extract_body_summary(page) or "상세 페이지 참고"
        rel = path.relative_to(wiki_dir())
        entry = f"- [[{link}]] — {desc}  `({rel.as_posix()})`"
        if entry not in existing:
            lines.append(entry)
            existing.add(entry)

    idx_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
