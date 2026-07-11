"""
dental_ai/core/wiki_retrieval.py
==================================
Multi-phase retrieval: token + FAISS + graph expansion.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Optional

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from dental_ai.core.rag_config import load_rag_config, wiki_dir
from dental_ai.core.rag_store import format_source_citation
from dental_ai.core.wiki_graph import expand_neighbors, load_wiki_graph
from dental_ai.core.wiki_schema import extract_wikilinks, list_wiki_pages, resolve_wikilink

_CJK_RE = re.compile(r"[\uac00-\ud7af\u3130-\u318f]+")
_TOKEN_RE = re.compile(r"[\w가-힣]+", re.UNICODE)
# Hanja / CJK ideographs in wiki sources (often mistaken for Japanese)
_CJK_IDEOGRAPH_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]+")
_HANJA_PAREN_RE = re.compile(r"\([^)]*[\u4e00-\u9fff][^)]*\)")

# Generic query words that appear in almost every wiki chunk (e.g. [상세 설명])
_QUERY_STOPWORDS = frozenset({
    "설명", "알려", "알려줘", "알려주세요", "뭐야", "무엇", "이란", "대해", "에대해",
    "about", "what", "explain", "tell", "해줘", "해주세요", "문의", "질문", "좀",
    "주세요", "합니다", "하세요", "인가요", "인가", "있나요", "있어", "있나",
})

# Section headers that carry the main article body
_PREFERRED_SECTIONS = frozenset({"상세 설명", "한 줄 설명"})


def sanitize_context_for_llm(text: str) -> str:
    """Remove hanja/CJK from RAG context to reduce mixed-language LLM output."""
    text = _HANJA_PAREN_RE.sub("", text)
    text = _CJK_IDEOGRAPH_RE.sub("", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _tokenize(query: str) -> list[str]:
    tokens: list[str] = []
    for word in _TOKEN_RE.findall(query.lower()):
        tokens.append(word)
        if _CJK_RE.search(word) and len(word) >= 2:
            for i in range(len(word) - 1):
                tokens.append(word[i: i + 2])
    return tokens


def _content_tokens(query: str) -> list[str]:
    """Tokens used for scoring, with stopwords removed."""
    seen: set[str] = set()
    out: list[str] = []
    for t in _tokenize(query):
        if t in _QUERY_STOPWORDS or len(t) < 2:
            continue
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _query_phrases(query: str) -> list[str]:
    """Multi-word phrases from query after stopword removal."""
    words = [w for w in _TOKEN_RE.findall(query.lower()) if w not in _QUERY_STOPWORDS]
    phrases: list[str] = []
    if len(words) >= 2:
        phrases.append(" ".join(words))
        for i in range(len(words)):
            for j in range(i + 2, len(words) + 1):
                phrases.append(" ".join(words[i:j]))
    elif len(words) == 1:
        phrases.append(words[0])
    # dedupe preserving order
    return list(dict.fromkeys(p for p in phrases if len(p) >= 2))


def _exact_match_bonus(
    query: str,
    chunk: str,
    meta: dict,
    bonus_title: float,
    bonus_phrase: float,
) -> float:
    bonus = 0.0
    q = query.lower().strip()
    title = str(meta.get("term") or meta.get("title", "")).lower()
    source = str(meta.get("source", "")).lower()
    stem = source.removesuffix(".md")

    for phrase in _query_phrases(query):
        if phrase in title:
            bonus += bonus_title
        if phrase in stem:
            bonus += bonus_title * 0.8
        if phrase in chunk.lower():
            bonus += bonus_phrase

    if q and (q in title or q in chunk.lower()):
        bonus += bonus_phrase * 1.5

    return bonus


def token_search(
    query: str,
    rag_data: dict[str, Any],
    top_k: int = 10,
) -> list[tuple[int, float]]:
    tokens = _content_tokens(query)
    phrases = _query_phrases(query)
    if not tokens and not phrases:
        return []

    cfg = load_rag_config()
    title_bonus = float(cfg.get("retrieval_title_token_bonus", 10.0))
    exact_title = float(cfg.get("retrieval_exact_match_bonus", 50.0))
    exact_phrase = float(cfg.get("retrieval_phrase_match_bonus", 25.0))
    section_bonus = float(cfg.get("retrieval_section_bonus", 8.0))

    scores: dict[int, float] = {}
    chunks = rag_data.get("chunks", [])
    meta = rag_data.get("metadata", [])

    for i, (chunk, m) in enumerate(zip(chunks, meta)):
        text = (
            chunk + " "
            + str(m.get("term", "")) + " "
            + str(m.get("title", "")) + " "
            + str(m.get("source", ""))
        ).lower()

        s = 0.0
        for t in tokens:
            if t in text:
                s += 1.0

        label = str(m.get("term") or m.get("title", "")).lower()
        for t in tokens:
            if t in label:
                s += title_bonus

        s += _exact_match_bonus(query, chunk, m, exact_title, exact_phrase)

        section = str(m.get("section", ""))
        if section in _PREFERRED_SECTIONS:
            s += section_bonus
        elif section == "(서문)":
            s -= section_bonus * 0.5

        if s > 0:
            scores[i] = s

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return ranked[:top_k]


def _page_match_labels(page) -> list[str]:
    """Lowercase labels for matching a wiki page to a query."""
    labels: list[str] = []
    stem = page.path.stem.lower()
    labels.append(stem)
    m = re.match(r"^\d+_(.+)$", stem)
    if m:
        labels.append(m.group(1))
    for field in ("term", "title"):
        v = str(getattr(page, field, "") or "").strip().lower()
        if v:
            labels.append(v)
    return list(dict.fromkeys(labels))


def index_wiki_search(
    query: str,
    rag_data: dict[str, Any],
    top_k: int = 10,
) -> list[tuple[int, float]]:
    """
    Wiki-first phase: match query against index.md wikilinks and page titles,
    then score indexed chunks for those pages.
    """
    cfg = load_rag_config()
    if not cfg.get("wiki_first_enabled", True):
        return []

    idx_path = wiki_dir() / "index.md"
    matched_targets: set[str] = set()
    phrases = _query_phrases(query)
    tokens = _content_tokens(query)

    if idx_path.exists():
        index_text = idx_path.read_text(encoding="utf-8")
        for link in extract_wikilinks(index_text):
            link_l = link.lower()
            for phrase in phrases:
                if phrase in link_l or link_l in phrase:
                    matched_targets.add(link)
            for t in tokens:
                if len(t) >= 2 and t in link_l:
                    matched_targets.add(link)

    pages = list_wiki_pages()
    matched_paths: set[str] = set()
    for target in matched_targets:
        page = resolve_wikilink(target, pages)
        if page:
            matched_paths.add(str(page.path.resolve()))

    for page in pages:
        for label in _page_match_labels(page):
            for phrase in phrases:
                if len(phrase) >= 2 and phrase in label:
                    matched_paths.add(str(page.path.resolve()))
                    break
            else:
                for t in tokens:
                    if len(t) >= 2 and t in label:
                        matched_paths.add(str(page.path.resolve()))
                        break

    if not matched_paths:
        return []

    base_score = float(cfg.get("retrieval_index_match_score", 80.0))
    scores: dict[int, float] = {}
    meta = rag_data.get("metadata", [])
    chunks = rag_data.get("chunks", [])

    for i, m in enumerate(meta):
        path = str(m.get("path", "")).lower()
        source = str(m.get("source", "")).lower()
        term = str(m.get("term", "")).lower()
        title = str(m.get("title", "")).lower()
        chunk_l = chunks[i].lower() if i < len(chunks) else ""

        for mp in matched_paths:
            mp_l = Path(mp).as_posix().lower()
            stem = Path(mp).stem.lower()
            stem_bare = re.sub(r"^\d+_", "", stem)
            if (
                mp_l in path
                or stem in path
                or stem in source
                or stem_bare in term
                or stem_bare in title
                or stem_bare in chunk_l
            ):
                scores[i] = scores.get(i, 0) + base_score
                for phrase in phrases:
                    if phrase in term or phrase in title:
                        scores[i] += base_score * 0.5
                break

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return ranked[:top_k]


def vector_search(
    query: str,
    rag_data: dict[str, Any],
    encode_fn,
    top_k: int = 5,
) -> list[tuple[int, float]]:
    index = rag_data.get("index")
    if index is None:
        return []
    # Strip stopwords for cleaner embedding query
    content = _content_tokens(query)
    embed_q = " ".join(content) if content else query
    qe = encode_fn([embed_q])
    if isinstance(qe, np.ndarray):
        qv = np.array(qe, dtype="float32")
    else:
        qv = np.array(qe[0:1], dtype="float32")
    k = min(top_k, len(rag_data.get("chunks", [])))
    if k == 0:
        return []
    dists, idxs = index.search(qv, k)
    results: list[tuple[int, float]] = []
    for dist, idx in zip(dists[0], idxs[0]):
        if idx == -1:
            continue
        sim = 1.0 / (1.0 + float(dist))
        results.append((int(idx), sim))
    return results


def multi_phase_retrieve(
    query: str,
    rag_data: dict[str, Any],
    encode_fn,
    top_k: Optional[int] = None,
) -> list[tuple[int, float, str]]:
    """Return list of (chunk_index, score, phase_label)."""
    cfg = load_rag_config()
    k = top_k or int(cfg.get("top_k", 8))
    tw = float(cfg.get("retrieval_token_weight", 1.0))
    vw = float(cfg.get("retrieval_vector_weight", 2.0))
    gw = float(cfg.get("retrieval_graph_weight", 1.5))
    hops = int(cfg.get("retrieval_graph_hops", 2))
    pool = int(cfg.get("retrieval_candidate_multiplier", 5))

    combined: dict[int, float] = {}
    phases: dict[int, str] = {}

    def _phase(idx: int, label: str) -> None:
        if idx in phases:
            if label not in phases[idx]:
                phases[idx] = f"{phases[idx]}+{label}"
        else:
            phases[idx] = label

    iw = float(cfg.get("retrieval_index_weight", 3.0))
    for idx, sc in index_wiki_search(query, rag_data, top_k=k * pool):
        combined[idx] = combined.get(idx, 0) + sc * iw
        _phase(idx, "index")

    for idx, sc in token_search(query, rag_data, top_k=k * pool):
        combined[idx] = combined.get(idx, 0) + sc * tw
        _phase(idx, "token")

    for idx, sc in vector_search(query, rag_data, encode_fn, top_k=k * 3):
        combined[idx] = combined.get(idx, 0) + sc * vw
        _phase(idx, "vector")

    meta = rag_data.get("metadata", [])
    seeds = []
    for idx in sorted(combined, key=combined.get, reverse=True)[:k * 2]:
        if idx < len(meta):
            seeds.append(meta[idx].get("path", ""))

    graph_scores = expand_neighbors(seeds, hops=hops)
    path_to_indices: dict[str, list[int]] = {}
    for i, m in enumerate(meta):
        path_to_indices.setdefault(m.get("path", ""), []).append(i)

    for path, gsc in graph_scores.items():
        for idx in path_to_indices.get(path, []):
            combined[idx] = combined.get(idx, 0) + gsc * gw
            _phase(idx, "graph")

    ranked = sorted(combined.items(), key=lambda x: x[1], reverse=True)[:k]
    return [(idx, sc, phases.get(idx, "merged")) for idx, sc in ranked]


def build_context(
    query: str,
    rag_data: dict[str, Any],
    encode_fn,
    top_k: Optional[int] = None,
) -> tuple[str, list[dict], float]:
    """Build RAG context string, metadata list, and confidence score."""
    cfg = load_rag_config()
    budget = int(cfg.get("context_budget_chars", 8000))
    ranked = multi_phase_retrieve(query, rag_data, encode_fn, top_k)

    chunks = rag_data.get("chunks", [])
    embeddings = rag_data.get("embeddings")
    meta_list: list[dict] = []
    parts: list[str] = []
    total = 0

    content = _content_tokens(query)
    embed_q = " ".join(content) if content else query
    qe = encode_fn([embed_q])
    emb_rows = []
    for idx, _, _ in ranked:
        if idx < len(chunks):
            emb_rows.append(embeddings[idx])

    conf = 0.0
    if emb_rows:
        sims = cosine_similarity(qe, np.stack(emb_rows))[0]
        conf = float(np.mean(sims)) * 100

    for n, (idx, _, phase) in enumerate(ranked, start=1):
        if idx >= len(chunks):
            continue
        m = rag_data["metadata"][idx]
        cite = format_source_citation(m, n)
        block = f"{cite}\n{chunks[idx]}"
        block = sanitize_context_for_llm(block)
        if not block.strip():
            continue
        if total + len(block) > budget:
            break
        parts.append(block)
        meta_list.append({**m, "rank": n, "phase": phase})
        total += len(block)

    return "\n\n".join(parts), meta_list, conf
