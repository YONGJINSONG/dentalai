# RAG 코퍼스 (문서 저장소)

이 폴더에 **PDF**와 **Markdown 위키**를 넣으면 **문서 Q&A (RAG)** 에서 검색·질의할 수 있습니다.

## 폴더 구조

```text
data/rag_corpus/
  *.pdf              # PDF 문서 (코퍼스 루트)
  wiki/              # Markdown 위키 (하위 폴더 포함)
    응급-상담-위키.md
    procedures/      # 하위 디렉터리도 색인됨
  inbox/             # UI 업로드 임시 폴더
  README.md          # 이 파일 (색인 제외)
```

## 문서 추가 방법

### 방법 1: 폴더에 직접 복사 (권장)

1. PDF는 `data/rag_corpus/` 에, Markdown은 `data/rag_corpus/wiki/` 에 복사합니다.
2. 앱을 실행하고 **문서 Q&A** 패널에서 **인덱스 갱신** 을 클릭합니다.

### 방법 2: 앱에서 추가 (inbox)

1. **문서 추가 (inbox)** 버튼으로 PDF 또는 `.md` 파일을 선택합니다.
2. PDF는 코퍼스 루트로, Markdown은 `wiki/` 로 이동한 뒤 색인됩니다.

## Markdown 위키 청킹

- `##` / `###` 헤더 기준으로 섹션 분리
- 긴 섹션은 설정된 `chunk_size`로 슬라이딩 윈도우 분할
- RAG 인용: `[출처 N | wiki/파일.md | 섹션: 제목]`

## 색인 파일 위치

- 자동 생성: `data/rag_index/` (git 제외)
- 앱 재시작 후에도 `data/rag_index/` 가 있으면 자동 로드됩니다.

## 임베딩 모델 변경 시

`config/models.yaml` 의 `embedding` 값을 바꾼 경우 **전체 재색인** 이 필요합니다.

```powershell
Remove-Item -Recurse -Force data\rag_index
```

## 샘플 파일 생성

```powershell
python scripts/build_sample_corpus.py          # PDF + wiki
python scripts/build_sample_corpus.py --pdf    # PDF만
python scripts/build_sample_corpus.py --wiki   # wiki만
```

## 면책

본 코퍼스는 업무 **참고용**입니다. 급여·심사·진료 판단의 최종 책임은 면허를 가진 치과의사에게 있습니다.
