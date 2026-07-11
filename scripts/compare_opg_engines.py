#!/usr/bin/env python3
"""
Compare OPG analysis: DentFound sidecar vs Ollama qwen2.5vl.

  python scripts/compare_opg_engines.py --image samples/opg.png
  python scripts/compare_opg_engines.py --image opg.png --question "Is there dental caries?"
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _run_ollama(image: Path, question: str) -> dict:
    import base64

    import ollama

    from dental_ai.core.constants import IMAGE_SYSTEM_PROMPT
    from dental_ai.core.model_config import model_supports_vision, resolve_image_model

    model = resolve_image_model()
    if not model_supports_vision(model):
        return {"ok": False, "engine": "ollama", "error": f"Vision model unavailable: {model}"}

    q = question or "이 파노라마 방사선에서 보이는 소견을 설명해 주세요."
    img_b64 = base64.b64encode(image.read_bytes()).decode("utf-8")
    t0 = time.perf_counter()
    try:
        resp = ollama.chat(
            model=model,
            messages=[
                {"role": "system", "content": IMAGE_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": q,
                    "images": [img_b64],
                },
            ],
        )
        text = resp["message"]["content"].strip()
        return {
            "ok": True,
            "engine": "ollama",
            "model": model,
            "latency_sec": round(time.perf_counter() - t0, 2),
            "text": text,
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "ollama",
            "model": model,
            "latency_sec": round(time.perf_counter() - t0, 2),
            "error": str(exc),
        }


def _run_dentfound(image: Path, question: str) -> dict:
    from dental_ai.core.dentfound_client import analyze_opg, health_check, is_dentfound_available

    if not is_dentfound_available():
        hc = health_check()
        return {
            "ok": False,
            "engine": "dentfound",
            "error": hc.get("error") or "DentFound sidecar not available (enable in config/models.yaml)",
        }

    t0 = time.perf_counter()
    try:
        text = analyze_opg(image, question=question)
        return {
            "ok": True,
            "engine": "dentfound",
            "latency_sec": round(time.perf_counter() - t0, 2),
            "text": text,
        }
    except Exception as exc:
        return {
            "ok": False,
            "engine": "dentfound",
            "latency_sec": round(time.perf_counter() - t0, 2),
            "error": str(exc),
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="A/B OPG engine comparison")
    parser.add_argument("--image", required=True, help="Path to panoramic X-ray image")
    parser.add_argument("--question", default="", help="Optional clinical question")
    parser.add_argument("--out", default="", help="Save JSON report to path")
    parser.add_argument("--ollama-only", action="store_true")
    parser.add_argument("--dentfound-only", action="store_true")
    args = parser.parse_args()

    image = Path(args.image).resolve()
    if not image.is_file():
        print(f"Image not found: {image}")
        return 1

    report = {
        "image": str(image),
        "question": args.question,
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "results": {},
    }

    engines = []
    if not args.dentfound_only:
        engines.append("ollama")
    if not args.ollama_only:
        engines.append("dentfound")

    for name in engines:
        print(f"\n=== {name} ===")
        if name == "ollama":
            result = _run_ollama(image, args.question)
        else:
            result = _run_dentfound(image, args.question)
        report["results"][name] = result
        if result.get("ok"):
            print(f"OK ({result.get('latency_sec')}s)")
            print(result.get("text", "")[:2000])
        else:
            print(f"FAIL: {result.get('error')}")

    if args.out:
        out = Path(args.out)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSaved: {out}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
