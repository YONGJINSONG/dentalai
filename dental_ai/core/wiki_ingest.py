"""
dental_ai/core/wiki_ingest.py
================================
Two-step LLM wiki ingest from PDF sources (llm_wiki pattern).
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any, Callable, Optional

import ollama
import pdfplumber
import yaml

from dental_ai.core.constants import GENERAL_MODEL
from dental_ai.core.rag_config import (
    ingest_cache_dir,
    load_rag_config,
    project_root,
    sources_dir,
    wiki_dir,
)
from dental_ai.core.rag_store import file_sha256, list_corpus_pdfs
from dental_ai.core.wiki_schema import build_ingest_layer_context, list_wiki_pages
from dental_ai.core.wiki_index import append_pages_to_index, refresh_index

_PROMPTS_PATH = project_root() / "config" / "wiki_ingest_prompts.yaml"
_FILE_BLOCK_RE = re.compile(
    r"---FILE:\s*(.+?)\s*---\s*\n(.*?)(?=\n---FILE:|\Z)",
    re.DOTALL,
)


def _load_prompts() -> dict[str, str]:
    if not _PROMPTS_PATH.exists():
        return {}
    with _PROMPTS_PATH.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data if isinstance(data, dict) else {}


def _cache_path(pdf: Path) -> Path:
    return ingest_cache_dir() / f"{pdf.stem}.json"


def is_cached(pdf: Path) -> bool:
    cp = _cache_path(pdf)
    if not cp.exists():
        return False
    try:
        data = json.loads(cp.read_text(encoding="utf-8"))
        return data.get("sha256") == file_sha256(pdf)
    except (json.JSONDecodeError, OSError):
        return False


def mark_cached(pdf: Path, written_files: list[str]) -> None:
    ingest_cache_dir().mkdir(parents=True, exist_ok=True)
    payload = {
        "sha256": file_sha256(pdf),
        "source": str(pdf),
        "written_files": written_files,
    }
    _cache_path(pdf).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def extract_pdf_text(pdf: Path, max_chars: int = 12000) -> str:
    parts: list[str] = []
    with pdfplumber.open(pdf) as doc:
        for page in doc.pages:
            t = page.extract_text()
            if t:
                parts.append(t)
    text = "\n\n".join(parts).strip()
    return text[:max_chars]


def _rel_source(pdf: Path) -> str:
    try:
        return str(pdf.resolve().relative_to(project_root()))
    except ValueError:
        return str(pdf.resolve())



def _ollama_json(prompt: str, system: str) -> dict[str, Any]:
    resp = ollama.chat(
        model=GENERAL_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    text = resp["message"]["content"].strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {
            "entities": [],
            "concepts": [],
            "key_points": [text[:500]],
            "contradictions": [],
            "recommended_pages": [
                {"type": "source", "title": "원본 요약", "summary": text[:200]},
            ],
        }


def analyze_source(pdf: Path) -> dict[str, Any]:
    prompts = _load_prompts()
    pdf_text = extract_pdf_text(pdf)
    layer = build_ingest_layer_context()
    user = prompts.get("analyze_user", "").format(
        index_excerpt=layer["index_excerpt"],
        schema_excerpt=layer["schema_excerpt"],
        purpose_excerpt=layer["purpose_excerpt"],
        wiki_categories=layer["wiki_categories"],
        source_name=pdf.name,
        pdf_text=pdf_text,
    )
    system = prompts.get("analyze_system", "JSON만 출력하세요.")
    return _ollama_json(user, system)


def generate_wiki_files(pdf: Path, analysis: dict[str, Any]) -> list[Path]:
    prompts = _load_prompts()
    source_rel = _rel_source(pdf)
    layer = build_ingest_layer_context()
    user = prompts.get("generate_user", "").format(
        analysis_json=json.dumps(analysis, ensure_ascii=False, indent=2),
        schema_excerpt=layer["schema_excerpt"],
        purpose_excerpt=layer["purpose_excerpt"],
        wiki_categories=layer["wiki_categories"],
        source_rel=source_rel,
        source_name=pdf.name,
        source_stem=pdf.stem,
        today=date.today().isoformat(),
    )
    system = prompts.get("generate_system", "마크다운 위키를 생성하세요.")
    resp = ollama.chat(
        model=GENERAL_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    content = resp["message"]["content"]
    return _write_generated_files(content, pdf)


def _slugify(name: str) -> str:
    s = re.sub(r"[^\w가-힣\-]+", "-", name.strip())
    return s.strip("-") or "page"


def _write_generated_files(llm_output: str, pdf: Path) -> list[Path]:
    wdir = wiki_dir()
    written: list[Path] = []
    blocks = _FILE_BLOCK_RE.findall(llm_output)
    if not blocks:
        # fallback: single source summary
        rel = f"sources/{pdf.stem}.md"
        path = wdir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        body = llm_output.strip()
        if not body.startswith("---"):
            body = (
                f"---\ntype: source\ntitle: {pdf.stem}\n"
                f"sources:\n  - {_rel_source(pdf)}\n"
                f'updated: "{date.today().isoformat()}"\n---\n\n'
                + body
            )
        path.write_text(body, encoding="utf-8")
        written.append(path)
        return written

    for rel_path, body in blocks:
        rel_path = rel_path.strip().replace("\\", "/")
        if not rel_path.endswith(".md"):
            rel_path += ".md"
        path = wdir / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body.strip() + "\n", encoding="utf-8")
        written.append(path)
    return written


def append_log(action: str, files: list[str]) -> None:
    log_path = wiki_dir() / "log.md"
    from datetime import datetime, timezone
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"| {ts} | {action} | {', '.join(files)} |"
    if log_path.exists():
        text = log_path.read_text(encoding="utf-8")
        log_path.write_text(text.rstrip() + "\n" + line + "\n", encoding="utf-8")
    else:
        log_path.write_text(
            "# Wiki operation log\n\n| timestamp | action | files |\n"
            "|-----------|--------|-------|\n" + line + "\n",
            encoding="utf-8",
        )


def update_index(written: list[Path]) -> None:
    """Append newly written pages; full catalog rebuild runs after batch ingest."""
    append_pages_to_index(written)


def ingest_pdf(pdf: Path, force: bool = False) -> list[Path]:
    if not force and is_cached(pdf):
        return []
    analysis = analyze_source(pdf)
    written = generate_wiki_files(pdf, analysis)
    rels = [str(p.relative_to(wiki_dir())) for p in written]
    mark_cached(pdf, rels)
    append_log("ingest", [pdf.name] + [p.name for p in written])
    update_index(written)
    return written


def ingest_all_sources(
    force: bool = False,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
) -> list[Path]:
    pdfs = list_corpus_pdfs()
    all_written: list[Path] = []
    total = len(pdfs)
    for i, pdf in enumerate(pdfs):
        if progress_cb:
            progress_cb(pdf.name, i + 1, total)
        cfg = load_rag_config()
        if not force and is_cached(pdf):
            continue
        try:
            written = ingest_pdf(pdf, force=force)
            all_written.extend(written)
        except Exception:
            continue

    cfg = load_rag_config()
    if cfg.get("auto_enrich_index", True):
        try:
            def _index_cb(name: str, cur: int, tot: int) -> None:
                if progress_cb:
                    progress_cb(f"index: {name}", total + cur, total + tot)

            refresh_index(enrich=True, progress_cb=_index_cb)
        except Exception:
            pass

    return all_written


def list_pending_ingest() -> list[Path]:
    return [p for p in list_corpus_pdfs() if not is_cached(p)]
