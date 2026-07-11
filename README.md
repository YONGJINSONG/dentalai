# Dental AI Assistant (한국 치과 맞춤)

[denal_ai_assistant](https://github.com/Jianningli/denal_ai_assistant)를 기반으로 한 로컬 우선 치과 AI 데스크톱 앱입니다.

**Phase 0** — 프로젝트 기반 구축, 로컬 Ollama 모델 매핑, 환경 검증  
**Phase 1** — UI 전체 한국어 i18n, 로그인·패널 현지화, 한국어 LLM 프롬프트  
**Phase 2** — RAG 코퍼스 폴더, 디스크 인덱스 영속화, 한국어 임베딩

> 교육·업무 참고용입니다. 의료기기가 아니며 진단·처방을 대체하지 않습니다.

## 사전 요구사항

- Python 3.10+
- [Ollama](https://ollama.com/download)
- Windows 10/11 (개발 환경 기준)

## 빠른 시작

```powershell
cd F:\Projects\dental_ai

# 1. 가상환경 (권장)
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. 의존성 설치
pip install -r requirements.txt

# 3. 환경 검증 + 한국어 채팅 모델 생성
python scripts/verify_environment.py --create-chat-model

# 4. 앱 실행
python -m dental_ai
```

## 모델 설정

`config/models.yaml`에서 모델 이름을 변경할 수 있습니다. 환경 변수로도 덮어쓸 수 있습니다.

| 변수 | 설명 |
|------|------|
| `DENTAL_AI_CHAT_MODEL` | 커스텀 채팅 모델 (기본: `dental_assistant_ko`) |
| `DENTAL_AI_GENERAL_MODEL` | PDF/Excel/RAG용 (기본: `llama3.1:8b`) |
| `DENTAL_AI_IMAGE_MODEL` | 이미지 분석 (기본: `qwen2.5vl:7b`) |
| `DENTAL_AI_EMBED_MODEL` | RAG 임베딩 |
| `DENTAL_AI_DENTFOUND_URL` | OPG 전용 DentFound sidecar URL |
| `DENTAL_AI_DENTFOUND_ENABLED` | `1`이면 OPG 하이브리드 라우팅 활성 |

### OPG 하이브리드 (DentFound + Ollama)

파노라마 방사선은 [DentFound](https://github.com/ahukui/DentFound) sidecar, 그 외 이미지는 Ollama 비전 모델을 사용합니다. 자세한 설정은 [docs/DENTFOUND.md](docs/DENTFOUND.md).

```powershell
# A/B 비교 (Ollama만 / DentFound sidecar 필요)
python scripts/compare_opg_engines.py --image path\to\opg.png
```

### 원본 대비 변경 사항 (Phase 0)

| 항목 | 원본 | 이 프로젝트 |
|------|------|-------------|
| 채팅 모델 | `personaldentalassistantadvanced_xml` | `dental_assistant_ko` (한국어 modelfile) |
| 일반 LLM | `llama3:8b` | `llama3.1:8b` |
| 비전 모델 | `gemma4:e4b` (카탈로그 미확인) | `qwen2.5vl:7b` (Ollama 공식 비전 모델) |

## 스크립트

```powershell
# 환경 검증
python scripts/verify_environment.py

# JSON 리포트
python scripts/verify_environment.py --json

# 한국어/영어 응답 벤치마크
python scripts/benchmark_models.py
```

## 프로젝트 구조

```text
dental_ai/                 # 앱 패키지 (PyQt6)
config/models.yaml         # 모델 설정
scripts/                   # 검증·벤치마크
requirements.txt
reference_repo/            # 원본 참조 클론 (제외 가능)
```

## RAG 코퍼스 (Phase 2)

PDF를 `data/rag_corpus/`에 넣고 앱에서 **인덱스 갱신** 하세요.

```powershell
python scripts/build_sample_corpus.py
python scripts/verify_environment.py --build-rag-index
```

자세한 내용: [data/rag_corpus/README.md](data/rag_corpus/README.md)

## 로케일 (Phase 1)

기본 언어는 `config/app.yaml`의 `locale: ko_KR` 입니다.

```powershell
# 영어 UI로 실행
$env:DENTAL_AI_LOCALE = "en_US"
python -m dental_ai
```

번역 파일: `locales/ko_KR.json`, `locales/en_US.json`

## 다음 단계 (Phase 3)

- 스캔 PDF OCR, txt/md 코퍼스 지원

## 라이선스

원본 프로젝트 MIT License 기반. `dental_ai/LICENSE` 참고.
