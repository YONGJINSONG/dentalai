# Phase 3c: llm_wiki 기반 개선

## 구현 요약

| 모듈 | 역할 |
|------|------|
| `wiki_schema.py` | YAML frontmatter, `[[wikilink]]` 파싱 |
| `wiki_ingest.py` | Ollama 2단계 PDF→wiki ingest + SHA256 캐시 |
| `wiki_graph.py` | 4-signal 그래프 + Louvain + `graph.json` |
| `wiki_retrieval.py` | 토큰 + FAISS + 그래프 멀티페이즈 검색 |
| `wiki_lint.py` | broken_link, orphan, frontmatter 등 |
| `wiki_graph_panel.py` | 지식 그래프 UI (WebEngine 또는 Matplotlib) |

## UI

- **문서 Q&A**: 위키 생성/갱신, Lint, 인덱스 갱신
- **지식 그래프**: 사이드바 nav (index 6)

## 설정

[`config/rag.yaml`](../config/rag.yaml) — `wiki_mode`, retrieval 가중치, `sources_subdir`, 3-Layer 옵션

## 3-Layer 아키텍처

| Layer | 경로 | 역할 |
|-------|------|------|
| 1. Sources | `data/rag_corpus/sources/` | 원본 PDF (불변, ingest는 읽기만) |
| 2. Wiki | `data/rag_corpus/wiki/` | 정제된 마크다운 + wikilink |
| 3. Schema | `wiki/schema.md`, `wiki/purpose.md`, `wiki/index.md` | ingest·Q&A 프롬프트에 주입 |

- **위키 생성/갱신**: `schema` + `purpose` + `index` 요약을 Ollama 프롬프트에 포함
- **문서 Q&A**: `purpose`/`schema` 요약을 시스템 프롬프트에 포함, `index_wiki_search`로 wiki-first 검색
- **index.md 갱신**: `wiki_index.refresh_index()` — 전체 페이지 카탈로그 + LLM 섹션/설명 보강

```powershell
python scripts/refresh_wiki_index.py           # LLM 보강 포함
python scripts/refresh_wiki_index.py --no-llm  # 결정론적 목록만
```

## 명령

```powershell
pip install -r requirements.txt
python scripts/build_sample_corpus.py
python scripts/verify_environment.py --build-rag-index
python scripts/build_sample_corpus.py --ingest-wiki   # Ollama 필요
```
