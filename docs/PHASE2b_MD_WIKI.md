# Phase 2b: RAG Markdown (LLM Wiki) 지원

## 개요

Phase 2 RAG에 Markdown(`.md`) 위키 문서 지원을 추가했습니다. `data/rag_corpus/wiki/` 하위의 문서가 PDF와 **동일한 FAISS 인덱스**에 색인됩니다.

## 주요 변경

| 영역 | 내용 |
|------|------|
| `config/rag.yaml` | `wiki_subdir`, `supported_extensions`, `exclude_files` |
| `rag_store.py` | PDF+MD 통합 스캔, 헤더 기반 MD 청킹, manifest `type` 필드 |
| `rag_panel.py` | PDF+MD 파일 다이얼로그, 혼합 코퍼스 표시, 섹션 인용 |
| `build_sample_corpus.py` | `--wiki` / `--pdf` 옵션 |
| `verify_environment.py` | `pdf_count`, `md_count` 보고 |

## Markdown 청킹

1. `##` / `###` 헤더로 섹션 분리
2. 섹션이 `chunk_size`(400자) 초과 시 슬라이딩 윈도우
3. 메타데이터: `type: md`, `section` (페이지 대신)

## 인용 형식

- PDF: `[출처 1 | 파일.pdf | 3페이지]`
- MD: `[출처 1 | wiki/파일.md | 섹션: 즉시 내원]`

## 재색인

```powershell
python scripts/build_sample_corpus.py
python scripts/verify_environment.py --build-rag-index
```

또는 앱 **문서 Q&A** → **인덱스 갱신** (증분 색인).

## 범위外 (향후)

- `.txt`, `.docx`
- OCR 스캔 PDF
- `[[위키 링크]]` 해석
