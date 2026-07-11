# Phase 2 완료 리포트

생성일: 2026-07-06

## 완료 항목

| 항목 | 상태 |
|------|------|
| `config/rag.yaml` | 완료 |
| `data/rag_corpus/` + inbox | 완료 |
| `dental_ai/core/rag_store.py` | 완료 |
| 디스크 영속 인덱스 (`data/rag_index/`) | 완료 |
| 증분/전체 재색인 UI | 완료 |
| 한국어 임베딩 (`jhgan/ko-sroberta-multitask`) | 완료 |
| 샘플 PDF 3종 | 완료 |

## 문서 추가 방법

1. PDF를 `data/rag_corpus/`에 복사
2. 앱 **문서 Q&A** → **인덱스 갱신**
3. 또는 **PDF 추가 (inbox)** 후 자동 갱신

## 샘플 코퍼스 생성

```powershell
python scripts/build_sample_corpus.py
python scripts/verify_environment.py --build-rag-index
```

## 임베딩 모델 변경 시

`config/models.yaml`의 `embedding` 변경 후:

```powershell
Remove-Item -Recurse -Force data\rag_index
python scripts/verify_environment.py --build-rag-index
```

## 디렉터리 구조

```text
data/
  rag_corpus/       # PDF 원본 (Git에 샘플 포함 가능)
    inbox/          # UI 업로드 임시
    README.md
  rag_index/        # 자동 생성 (gitignore)
    manifest.json
    index.faiss
    chunks.json
    embeddings.npy
```

## 다음 단계 (Phase 3)

- 스캔 PDF OCR (한글)
- `.txt` / `.md` 코퍼스 지원
- 문서 카테고리 필터
