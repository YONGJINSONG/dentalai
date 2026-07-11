---
type: schema
title: 치과 위키 스키마
updated: "2026-01-01"
---

# 치과 위키 스키마

## 페이지 유형

| type | 설명 | 경로 |
|------|------|------|
| source | 원본 PDF 요약 | `wiki/sources/` |
| entity | 인물·기관·약품 등 | `wiki/entities/` |
| concept | 개념·절차·가이드 | `wiki/concepts/` |
| synthesis | 여러 출처 종합 | `wiki/` |
| index | 카탈로그 | `wiki/index.md` |

## YAML frontmatter (필수)

```yaml
---
type: concept
title: 페이지 제목
sources:
  - data/rag_corpus/sources/파일.pdf
updated: "YYYY-MM-DD"
---
```

## 작성 규칙

- 한국어로 작성
- `##` / `###` 헤더로 섹션 구분
- 관련 페이지는 `[[페이지명]]` wikilink 사용
- 임상 진단·청구 최종 판단은 치과의사에게 있음을 명시

## 인용 형식 (RAG)

`[출처 N | wiki/파일.md | 섹션: 제목]`
