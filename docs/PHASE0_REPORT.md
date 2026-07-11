# Phase 0 완료 리포트

생성일: 2026-07-06

## 완료 항목

| 항목 | 상태 |
|------|------|
| 원본 코드 이전 (`dental_ai/` 패키지) | 완료 |
| `config/models.yaml` 모델 설정 | 완료 |
| 한국어 modelfile (`dental_assistant_ko`) | 완료 |
| 환경 검증 스크립트 | 완료 |
| 의존성 설치 | 완료 |
| Ollama 커스텀 모델 생성 | 완료 |

## 로컬 모델 매핑

| 용도 | 원본 | Phase 0 |
|------|------|---------|
| 채팅 | personaldentalassistantadvanced_xml | dental_assistant_ko |
| 일반 LLM | llama3:8b | llama3.1:8b |
| 이미지 | gemma4:e4b (미확인) | Qwen2.5-VL-7B-Instruct |
| 임베딩 | all-MiniLM-L6-v2 | 동일 (Phase 2에서 한국어 임베딩 검토) |

## 실행 방법

```powershell
cd F:\Projects\dental_ai
python scripts/verify_environment.py
python -m dental_ai
```

## 벤치마크

```powershell
python scripts/benchmark_models.py
```

## Phase 1 권장 작업

1. UI 전체 한국어 i18n (`locales/ko_KR.json`)
2. 로그인·사이드바·패널 라벨 현지화
3. 한국 치과 RAG 샘플 문서 추가
