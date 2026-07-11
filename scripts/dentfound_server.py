#!/usr/bin/env python3
"""
DentFound HTTP sidecar for dental_ai (run on Linux/WSL2 with CUDA).

  conda activate dentfound
  export DENTFOUND_CHECKPOINT=/path/to/checkpoint
  python scripts/dentfound_server.py

Endpoints:
  GET  /health
  POST /analyze  (multipart: image file, question optional)
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

try:
    from fastapi import FastAPI, File, Form, UploadFile
    from fastapi.responses import JSONResponse
    import uvicorn
except ImportError as exc:
    raise SystemExit(
        "Install sidecar deps: pip install fastapi uvicorn python-multipart"
    ) from exc

app = FastAPI(title="DentFound Sidecar", version="1.0")
_inference = None


def _default_question(question: Optional[str]) -> str:
    q = (question or "").strip()
    if q:
        if "<image>" not in q.lower():
            return f"<image>{q}"
        return q
    return (
        "<image>Describe the findings and impressions of this panoramic radiograph."
    )


def _load_inference():
    global _inference
    if _inference is not None:
        return _inference

    dentfound_repo = os.environ.get("DENTFOUND_DIR", str(ROOT / "external" / "DentFound"))
    if dentfound_repo not in sys.path:
        sys.path.insert(0, dentfound_repo)

    checkpoint = os.environ.get("DENTFOUND_CHECKPOINT", "")
    if not checkpoint:
        raise RuntimeError(
            "Set DENTFOUND_CHECKPOINT to the fine-tuned DentFound model directory."
        )

    from types import SimpleNamespace

    # Lazy import DentFound inference stack
    from Inference import DentFoundInference  # type: ignore[import-untyped]

    args = SimpleNamespace(
        model_path=checkpoint,
        model_base=os.environ.get("DENTFOUND_MODEL_BASE") or None,
        conv_mode=os.environ.get("DENTFOUND_CONV_MODE", "v1"),
        temperature=float(os.environ.get("DENTFOUND_TEMPERATURE", "0.2")),
        top_p=float(os.environ.get("DENTFOUND_TOP_P", "0.7")),
        num_beams=int(os.environ.get("DENTFOUND_NUM_BEAMS", "1")),
        max_new_tokens=int(os.environ.get("DENTFOUND_MAX_TOKENS", "512")),
    )
    _inference = DentFoundInference(args)
    return _inference


@app.get("/health")
def health():
    checkpoint = os.environ.get("DENTFOUND_CHECKPOINT", "")
    ready = False
    error = ""
    try:
        _load_inference()
        ready = True
    except Exception as exc:
        error = str(exc)
    return {
        "ok": ready,
        "engine": "dentfound",
        "checkpoint": checkpoint,
        "error": error,
    }


@app.post("/analyze")
async def analyze(
    image: UploadFile = File(...),
    question: str = Form(""),
):
    try:
        inf = _load_inference()
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"ok": False, "error": str(exc)},
        )

    suffix = Path(image.filename or "opg.png").suffix or ".png"
    tmp = Path(tempfile.gettempdir()) / f"dentfound_{uuid.uuid4().hex}{suffix}"
    try:
        data = await image.read()
        tmp.write_bytes(data)
        human_q = _default_question(question)
        sample = {
            "id": uuid.uuid4().hex,
            "image": str(tmp),
            "conversations": [
                {"from": "human", "value": human_q},
                {"from": "gpt", "value": ""},
            ],
        }
        result = inf.process_single_sample(sample)
        if result.get("status") != "Success":
            return JSONResponse(
                status_code=500,
                content={
                    "ok": False,
                    "error": result.get("error") or result.get("status"),
                },
            )
        return {
            "ok": True,
            "engine": "dentfound",
            "question": human_q,
            "prediction": result.get("prediction", ""),
        }
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="DentFound HTTP sidecar")
    parser.add_argument("--host", default=os.environ.get("DENTFOUND_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DENTFOUND_PORT", "8765")))
    args = parser.parse_args()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
