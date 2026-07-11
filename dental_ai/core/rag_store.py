"""
dental_ai/core/rag_store.py
=============================
Persistent RAG corpus indexing: PDF + Markdown wiki, FAISS, disk storage.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import faiss
import numpy as np
import pdfplumber

from dental_ai.core.constants import EMBED_MODEL_NAME
from dental_ai.core.rag_config import (
    chunks_path,
    corpus_dir,
    embeddings_path,
    excluded_filenames,
    faiss_path,
    inbox_dir,
    index_dir,
    load_rag_config,
    manifest_path,
    project_root,
    sources_dir,
    supported_extensions,
    wiki_dir,
)
from dental_ai.core.wiki_schema import (
    extract_wikilinks,
    is_indexable_wiki_file,
    parse_wiki_page,
    strip_frontmatter_for_chunking,
)

MANIFEST_VERSION = 2
_MD_HEADER_RE = re.compile(r"^(#{2,3})\s+(.+)$")


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def _is_excluded(path: Path) -> bool:
    return path.name in excluded_filenames()


def _in_inbox(path: Path) -> bool:
    try:
        return inbox_dir().resolve() in path.resolve().parents
    except ValueError:
        return False


def _file_type(path: Path) -> str:
    return "md" if path.suffix.lower() == ".md" else "pdf"


def list_corpus_pdfs() -> list[Path]:
    root = corpus_dir()
    root.mkdir(parents=True, exist_ok=True)
    sdir = sources_dir()
    sdir.mkdir(parents=True, exist_ok=True)
    pdfs: list[Path] = []
    for base in (root, sdir):
        for p in sorted(base.rglob("*.pdf")):
            if _in_inbox(p) or _is_excluded(p):
                continue
            pdfs.append(p.resolve())
    return sorted(set(pdfs), key=lambda x: str(x))


def list_corpus_markdown() -> list[Path]:
    wdir = wiki_dir()
    wdir.mkdir(parents=True, exist_ok=True)
    mds: list[Path] = []
    for p in sorted(wdir.rglob("*.md")):
        if _is_excluded(p) or not is_indexable_wiki_file(p):
            continue
        mds.append(p.resolve())
    return mds


def list_corpus_files() -> list[Path]:
    """All indexable PDF + Markdown files in the corpus."""
    return sorted(set(list_corpus_pdfs() + list_corpus_markdown()), key=lambda p: str(p))


def list_inbox_files() -> list[Path]:
    ib = inbox_dir()
    ib.mkdir(parents=True, exist_ok=True)
    exts = set(supported_extensions())
    files: list[Path] = []
    for p in sorted(ib.iterdir()):
        if p.is_file() and p.suffix.lower() in exts:
            files.append(p.resolve())
    return files


def list_inbox_pdfs() -> list[Path]:
    return [p for p in list_inbox_files() if p.suffix.lower() == ".pdf"]


def import_inbox_to_corpus() -> list[Path]:
    """Move inbox files: PDF -> sources/, MD -> wiki/. Never overwrites sources/."""
    imported: list[Path] = []
    corpus_dir().mkdir(parents=True, exist_ok=True)
    wiki_dir().mkdir(parents=True, exist_ok=True)
    sources_dir().mkdir(parents=True, exist_ok=True)

    for src in list_inbox_files():
        if src.suffix.lower() == ".md":
            target = wiki_dir() / src.name
        else:
            target = sources_dir() / src.name
        # sources_immutable: existing PDFs in sources/ are never replaced
        if target.exists():
            stem, suffix = target.stem, target.suffix
            n = 1
            while target.exists():
                target = target.parent / f"{stem}_{n}{suffix}"
                n += 1
        shutil.move(str(src), str(target))
        imported.append(target.resolve())
    return imported


def all_indexable_files(extra_paths: Optional[list[str]] = None) -> list[Path]:
    paths = list_corpus_files()
    exts = set(supported_extensions())
    if extra_paths:
        for p in extra_paths:
            path = Path(p).resolve()
            if path.suffix.lower() in exts and path.exists():
                if path not in paths:
                    paths.append(path)
    return paths


def all_indexable_pdfs(extra_paths: Optional[list[str]] = None) -> list[Path]:
    """Backward-compatible alias."""
    return all_indexable_files(extra_paths)


def _rel_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(project_root()))
    except ValueError:
        return str(path.resolve())


def _slide_chunks(
    text: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    stride = max(chunk_size - chunk_overlap, 50)
    parts: list[str] = []
    pos = 0
    while pos < len(text):
        piece = text[pos: pos + chunk_size].strip()
        if piece:
            parts.append(piece)
        pos += stride
    return parts


def extract_chunks_from_pdf(
    path: Path,
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[list[str], list[dict]]:
    chunks: list[str] = []
    meta: list[dict] = []
    fname = path.name
    stride = max(chunk_size - chunk_overlap, 50)
    with pdfplumber.open(path) as pdf:
        for pn, page in enumerate(pdf.pages):
            text = page.extract_text()
            if not text:
                continue
            pos = 0
            while pos < len(text):
                chunk = text[pos: pos + chunk_size].strip()
                if chunk:
                    chunks.append(chunk)
                    meta.append({
                        "source": fname,
                        "path": _rel_path(path),
                        "type": "pdf",
                        "page": pn + 1,
                        "char_offset": pos,
                    })
                pos += stride
    return chunks, meta


def extract_chunks_from_markdown(
    path: Path,
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[list[str], list[dict]]:
    raw = path.read_text(encoding="utf-8")
    page = parse_wiki_page(path, project_root())
    text = strip_frontmatter_for_chunking(raw)
    fname = path.name
    rel = _rel_path(path)
    wikilinks = page.wikilinks or extract_wikilinks(text)
    chunks: list[str] = []
    meta: list[dict] = []

    sections: list[tuple[str, str]] = []
    current_title = ""
    current_lines: list[str] = []

    for line in text.splitlines():
        m = _MD_HEADER_RE.match(line)
        if m:
            body = "\n".join(current_lines).strip()
            if body or current_title:
                sections.append((current_title or "(서문)", body))
            current_title = m.group(2).strip()
            current_lines = []
        else:
            current_lines.append(line)

    body = "\n".join(current_lines).strip()
    if body or current_title:
        sections.append((current_title or "(서문)", body))

    if not sections and text.strip():
        sections = [("(전체)", text.strip())]

    for section_title, section_body in sections:
        if not section_body:
            continue
        prefix = f"[{section_title}]\n" if section_title else ""
        full = prefix + section_body
        if len(full) <= chunk_size:
            pieces = [full]
        else:
            pieces = _slide_chunks(full, chunk_size, chunk_overlap)
        for piece in pieces:
            chunks.append(piece)
            meta.append({
                "source": fname,
                "path": rel,
                "type": "md",
                "section": section_title,
                "wiki_type": page.page_type,
                "title": page.title,
                "term": page.term,
                "wikilinks": wikilinks,
            })
    return chunks, meta


def extract_chunks(
    path: Path,
    chunk_size: int,
    chunk_overlap: int,
) -> tuple[list[str], list[dict]]:
    if path.suffix.lower() == ".md":
        return extract_chunks_from_markdown(path, chunk_size, chunk_overlap)
    return extract_chunks_from_pdf(path, chunk_size, chunk_overlap)


def _empty_rag_data(chunk_size: int, chunk_overlap: int) -> dict[str, Any]:
    return {
        "chunks": [],
        "metadata": [],
        "embeddings": np.zeros((0, 0), dtype="float32"),
        "index": None,
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
    }


def build_rag_data(
    file_paths: list[Path],
    encode_fn,
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
    existing: Optional[dict[str, Any]] = None,
    incremental: bool = False,
) -> dict[str, Any]:
    cfg = load_rag_config()
    cs = chunk_size if chunk_size is not None else int(cfg["chunk_size"])
    co = chunk_overlap if chunk_overlap is not None else int(cfg["chunk_overlap"])

    path_map = {str(p.resolve()): p for p in file_paths}
    new_hashes = {str(p.resolve()): file_sha256(p) for p in file_paths}

    kept_chunks: list[str] = []
    kept_meta: list[dict] = []
    kept_embeddings: list[np.ndarray] = []

    if incremental and existing and existing.get("chunks"):
        old_manifest = load_manifest() or {}
        old_files = {f["path"]: f for f in old_manifest.get("files", [])}
        old_meta = existing.get("metadata", [])
        old_chunks = existing.get("chunks", [])
        old_emb = existing.get("embeddings")
        if old_emb is not None and len(old_emb) == len(old_chunks):
            by_file: dict[str, list[int]] = {}
            for i, m in enumerate(old_meta):
                by_file.setdefault(m.get("path", m.get("source", "")), []).append(i)
            for fpath, indices in by_file.items():
                resolved = fpath
                if not Path(fpath).is_absolute():
                    resolved = str((project_root() / fpath).resolve())
                p = path_map.get(resolved) or path_map.get(str(Path(resolved).resolve()))
                if not p:
                    continue
                old_hash = old_files.get(fpath, {}).get("sha256") or old_files.get(
                    _rel_path(p), {}
                ).get("sha256")
                if old_hash and old_hash == new_hashes.get(str(p.resolve())):
                    for i in indices:
                        kept_chunks.append(old_chunks[i])
                        kept_meta.append(old_meta[i])
                        kept_embeddings.append(np.array(old_emb[i], dtype="float32"))

    new_chunks: list[str] = []
    new_meta: list[dict] = []

    for p in file_paths:
        rel = _rel_path(p)
        if any(m.get("path") == rel for m in kept_meta):
            continue
        cks, mts = extract_chunks(p, cs, co)
        new_chunks.extend(cks)
        new_meta.extend(mts)

    all_chunks = kept_chunks + new_chunks
    all_meta = kept_meta + new_meta

    if not all_chunks:
        return _empty_rag_data(cs, co)

    if new_chunks:
        new_emb = encode_fn(new_chunks)
        if isinstance(new_emb, np.ndarray):
            new_emb_list = [new_emb[i] for i in range(len(new_chunks))]
        else:
            new_emb_list = list(new_emb)
    else:
        new_emb_list = []

    emb_parts = kept_embeddings + new_emb_list
    embeddings = np.stack(emb_parts, axis=0).astype("float32")

    index = faiss.IndexFlatL2(embeddings.shape[1])
    index.add(embeddings)

    return {
        "chunks": all_chunks,
        "metadata": all_meta,
        "embeddings": embeddings,
        "index": index,
        "chunk_size": cs,
        "chunk_overlap": co,
    }


def load_manifest() -> Optional[dict[str, Any]]:
    mp = manifest_path()
    if not mp.exists():
        return None
    with mp.open(encoding="utf-8") as fh:
        return json.load(fh)


def save_index(rag_data: dict[str, Any], file_paths: list[Path]) -> None:
    idx_dir = index_dir()
    idx_dir.mkdir(parents=True, exist_ok=True)

    index = rag_data.get("index")
    embeddings = rag_data.get("embeddings")
    if index is None or embeddings is None or len(rag_data.get("chunks", [])) == 0:
        raise ValueError("Cannot save empty RAG index")

    faiss.write_index(index, str(faiss_path()))
    np.save(str(embeddings_path()), embeddings)

    payload = {
        "chunks": rag_data["chunks"],
        "metadata": rag_data["metadata"],
    }
    with chunks_path().open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    chunks_per_file: dict[str, int] = {}
    for m in rag_data["metadata"]:
        key = m.get("path", m.get("source", ""))
        chunks_per_file[key] = chunks_per_file.get(key, 0) + 1

    file_entries = []
    for p in file_paths:
        rel = _rel_path(p)
        file_entries.append({
            "path": rel,
            "sha256": file_sha256(p),
            "chunks": chunks_per_file.get(rel, 0),
            "type": _file_type(p),
        })

    manifest = {
        "version": MANIFEST_VERSION,
        "embed_model": EMBED_MODEL_NAME,
        "indexed_at": datetime.now(timezone.utc).isoformat(),
        "chunk_size": rag_data.get("chunk_size"),
        "chunk_overlap": rag_data.get("chunk_overlap"),
        "files": file_entries,
    }
    with manifest_path().open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)


def load_index() -> Optional[dict[str, Any]]:
    if not faiss_path().exists() or not chunks_path().exists():
        return None

    manifest = load_manifest()
    if manifest is None:
        return None

    if manifest.get("embed_model") != EMBED_MODEL_NAME:
        return None

    with chunks_path().open(encoding="utf-8") as fh:
        stored = json.load(fh)

    embeddings = np.load(str(embeddings_path()))
    index = faiss.read_index(str(faiss_path()))

    return {
        "chunks": stored["chunks"],
        "metadata": stored["metadata"],
        "embeddings": embeddings,
        "index": index,
        "chunk_size": manifest.get("chunk_size"),
        "chunk_overlap": manifest.get("chunk_overlap"),
        "manifest": manifest,
    }


def needs_rebuild() -> tuple[bool, str]:
    manifest = load_manifest()
    all_files = list_corpus_files()

    if manifest is None:
        if all_files:
            return True, "no_index"
        return False, "empty_corpus"

    if manifest.get("embed_model") != EMBED_MODEL_NAME:
        return True, "embed_model_changed"

    cfg = load_rag_config()
    if manifest.get("chunk_size") != cfg.get("chunk_size"):
        return True, "chunk_settings_changed"
    if manifest.get("chunk_overlap") != cfg.get("chunk_overlap"):
        return True, "chunk_settings_changed"

    indexed = {f["path"]: f["sha256"] for f in manifest.get("files", [])}
    current = {_rel_path(p): file_sha256(p) for p in all_files}

    if set(indexed.keys()) != set(current.keys()):
        return True, "files_changed"

    for path, sha in current.items():
        if indexed.get(path) != sha:
            return True, "files_changed"

    if not faiss_path().exists():
        return True, "index_missing"

    return False, "ok"


def corpus_status() -> dict[str, Any]:
    pdfs = list_corpus_pdfs()
    mds = list_corpus_markdown()
    inbox = list_inbox_files()
    manifest = load_manifest()
    loaded = load_index()
    rebuild, reason = needs_rebuild()
    total_chunks = len(loaded["chunks"]) if loaded else 0

    return {
        "corpus_count": len(pdfs) + len(mds),
        "pdf_count": len(pdfs),
        "md_count": len(mds),
        "inbox_count": len(inbox),
        "corpus_files": [p.name for p in pdfs + mds],
        "pdf_files": [p.name for p in pdfs],
        "md_files": [p.name for p in mds],
        "indexed": loaded is not None and not rebuild,
        "needs_rebuild": rebuild,
        "rebuild_reason": reason,
        "total_chunks": total_chunks,
        "embed_model": EMBED_MODEL_NAME,
        "manifest_embed_model": manifest.get("embed_model") if manifest else None,
    }


def format_source_citation(meta: dict, index: int) -> str:
    """Build a human-readable citation line for RAG context."""
    src = meta.get("source", "?")
    if meta.get("type") == "md" or meta.get("section"):
        section = meta.get("section", "")
        return f"[출처 {index} | {src} | 섹션: {section}]"
    page = meta.get("page", "?")
    return f"[출처 {index} | {src} | {page}페이지]"
