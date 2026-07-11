"""
dental_ai/core/image_engine.py
================================
Route image analysis to DentFound (OPG) or Ollama (general).
"""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Optional

from dental_ai.core.model_config import dentfound_config, general_model


class ImageAnalysisMode(str, Enum):
    AUTO = "auto"
    OPG = "opg"
    GENERAL = "general"


def detect_opg_heuristic(image_path: str | Path) -> bool:
    """Wide aspect ratio suggests panoramic radiograph."""
    try:
        from PIL import Image

        cfg = dentfound_config()
        threshold = float(cfg.get("auto_aspect_ratio", 1.35))
        with Image.open(image_path) as img:
            w, h = img.size
        if h <= 0:
            return False
        return (w / h) >= threshold
    except Exception:
        name = Path(image_path).name.lower()
        return any(k in name for k in ("pano", "panor", "opg", "파노", "전체"))


def resolve_image_engine(
    image_path: str | Path,
    mode: str | ImageAnalysisMode = ImageAnalysisMode.AUTO,
) -> str:
    """
    Return engine id: 'dentfound' or 'ollama'.
    """
    m = ImageAnalysisMode(mode) if isinstance(mode, str) else mode

    if m == ImageAnalysisMode.GENERAL:
        return "ollama"

    if m == ImageAnalysisMode.OPG:
        from dental_ai.core.dentfound_client import is_dentfound_available

        if is_dentfound_available():
            return "dentfound"
        return "ollama"

    # AUTO
    if detect_opg_heuristic(image_path):
        from dental_ai.core.dentfound_client import is_dentfound_available

        if is_dentfound_available():
            return "dentfound"
    return "ollama"


def engine_display_name(engine: str) -> str:
    if engine == "dentfound":
        return "DentFound (OPG)"
    from dental_ai.core.model_config import resolve_image_model

    return resolve_image_model()


def summarize_dentfound_korean(english_report: str, user_question: str = "") -> str:
    """Translate/summarize DentFound English report into Korean via general LLM."""
    import ollama

    prompt = f"""다음은 치과 파노라마 방사선 AI 분석 결과(영문)입니다.
치과 임상 교육·참고용으로 한국어로 요약·설명하세요.

규칙:
- 진단·처방 단정 금지, "~로 보입니다" 등 신중한 표현 사용
- FDI 치아 번호는 그대로 두고 한글 설명 병기
- 불확실한 부분은 전문의 확인 필요 명시
- 마지막에 교육·참고 목적 면책 한 줄

사용자 질문: {user_question or "(전체 소견 요약)"}

[영문 AI 소견]
{english_report}
"""
    resp = ollama.chat(
        model=general_model(),
        messages=[
            {
                "role": "system",
                "content": (
                    "당신은 치과 방사선 소견을 한국어로 풀어주는 교육용 어시스턴트입니다. "
                    "의료 진단이 아님을 유지하세요."
                ),
            },
            {"role": "user", "content": prompt},
        ],
    )
    return resp["message"]["content"].strip()


def format_dentfound_response(
    english_report: str,
    user_question: str = "",
    include_english: bool = True,
) -> str:
    cfg = dentfound_config()
    parts: list[str] = []

    if cfg.get("translate_ko", True):
        try:
            ko = summarize_dentfound_korean(english_report, user_question)
            parts.append("## 한국어 요약\n\n" + ko)
        except Exception as exc:
            parts.append(f"*(한국어 요약 실패: {exc})*")

    if include_english:
        parts.append("## English (DentFound)\n\n" + english_report)

    return "\n\n---\n\n".join(parts)
