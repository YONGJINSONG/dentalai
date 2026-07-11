# DentFound OPG 엔진 (하이브리드 이미지 분석)

파노라마(OPG) 방사선은 **DentFound** 전용 엔진, 그 외 이미지는 **Ollama qwen2.5vl**을 사용합니다.

## 아키텍처

```
dental_ai (Windows)  --HTTP-->  dentfound_server (WSL2/Linux + CUDA)
                     --Ollama--> qwen2.5vl (일반 이미지 / 한국어 요약)
```

## 1. WSL2/Linux 환경 구축

```bash
cd /mnt/f/Projects/dental_ai   # Windows 경로 예시
bash scripts/setup_dentfound.sh
```

사전학습 체크포인트 확보 후:

```bash
export DENTFOUND_CHECKPOINT=/path/to/checkpoint
export DENTFOUND_DIR=/path/to/DentFound
conda activate dentfound
python scripts/dentfound_server.py
```

헬스 체크:

```bash
curl http://127.0.0.1:8765/health
```

## 2. dental_ai 설정

[`config/models.yaml`](../config/models.yaml):

```yaml
dentfound:
  enabled: true
  endpoint: http://127.0.0.1:8765
  translate_ko: true
```

환경 변수:

- `DENTAL_AI_DENTFOUND_URL` — sidecar URL
- `DENTAL_AI_DENTFOUND_ENABLED` — `1` / `0`

## 3. 앱 사용

이미지 분석 패널에서 **분석 모드** 선택:

| 모드 | 동작 |
|------|------|
| 자동 | 가로형 파노라마 비율이면 DentFound, 아니면 Ollama |
| OPG (파노라마) | DentFound (fallback: Ollama) |
| 일반 | Ollama qwen2.5vl |

DentFound 결과는 영문이며, `translate_ko: true`이면 일반 LLM으로 한국어 요약이 붙습니다.

## 4. A/B 비교

```powershell
python scripts/compare_opg_engines.py --image path/to/opg.png
```

## 체크포인트

GitHub [ahukui/DentFound](https://github.com/ahukui/DentFound)에는 학습/추론 코드만 포함됩니다.  
논문 저자 또는 HuggingFace gated 모델에서 fine-tuned 가중치를 확보해야 합니다.
