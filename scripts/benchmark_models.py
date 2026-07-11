#!/usr/bin/env python3
"""
Quick Korean/English prompt benchmark for locally installed Ollama models.

Usage:
    python scripts/benchmark_models.py
    python scripts/benchmark_models.py --models llama3.1:8b qwen2.5:3b-instruct-q5_K_M
"""

from __future__ import annotations

import argparse
import json
import time

import ollama

PROMPT_KO = (
    "환자가 어제부터 오른쪽 아래 어금니가 씹을 때 시리다고 합니다. "
    "발열이나 부종은 없습니다. 긴급도와 추가로 물어볼 질문 2가지를 "
    "한국어로 간단히 답해주세요."
)

PROMPT_EN = (
    "A patient reports cold sensitivity on a lower right molar since yesterday. "
    "No fever or swelling. Give urgency level and 2 follow-up questions briefly."
)


def safe_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("cp949", errors="replace").decode("cp949"))
    start = time.perf_counter()
    try:
        resp = ollama.chat(
            model=name,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.3},
        )
        text = resp["message"]["content"]
        elapsed = time.perf_counter() - start
        return {
            "model": name,
            "ok": True,
            "seconds": round(elapsed, 2),
            "chars": len(text),
            "preview": text[:280].replace("\n", " "),
        }
    except Exception as exc:
        return {
            "model": name,
            "ok": False,
            "error": str(exc),
            "seconds": round(time.perf_counter() - start, 2),
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="*", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if args.models:
        models = args.models
    else:
        models = [
            "llama3.1:8b",
            "qwen2.5:3b-instruct-q5_K_M",
            "dental_assistant_ko",
        ]

    results = []
    for model in models:
        results.append({"ko": bench_model(model, PROMPT_KO)})
        results.append({"en": bench_model(model, PROMPT_EN)})

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0

    print("=" * 60)
    print("Dental AI - Model Benchmark (Phase 0)")
    print("=" * 60)
    for entry in results:
        lang = next(iter(entry))
        r = entry[lang]
        if r["ok"]:
            safe_print(
                f"\n[{lang.upper()}] {r['model']} - {r['seconds']}s, {r['chars']} chars"
            )
            safe_print(f"  {r['preview']}...")
        else:
            safe_print(f"\n[{lang.upper()}] {r['model']} - FAIL: {r.get('error')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
