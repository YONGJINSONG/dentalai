# Phase 1 완료 리포트

생성일: 2026-07-06

## 완료 항목

| 항목 | 상태 |
|------|------|
| JSON i18n (`dental_ai/core/i18n.py`) | 완료 |
| 한국어 locale (`locales/ko_KR.json`) | 완료 |
| 영어 fallback (`locales/en_US.json`) | 완료 |
| 로그인·메인·사이드바 한국어화 | 완료 |
| 6개 기능 패널 UI 한국어화 | 완료 |
| 검색 다이얼로그 한국어화 | 완료 |
| PDF/웹/RAG/Excel LLM 프롬프트 한국어 | 완료 |
| 한국어 UI 폰트 스택 | 완료 |

## 로케일 변경

```powershell
# 기본: config/app.yaml 의 locale: ko_KR
$env:DENTAL_AI_LOCALE = "en_US"
python -m dental_ai
```

## 다음 단계 (Phase 2)

- 한국 치과 RAG 코퍼스 (건보·심평원·학회 가이드)
- 한국어 임베딩 모델 (`ko-sroberta-multitask` 등)
- 샘플 PDF/Excel 데이터
