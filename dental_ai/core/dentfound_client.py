"""
dental_ai/core/dentfound_client.py
====================================
HTTP client for DentFound OPG sidecar (Linux/WSL2 + CUDA).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import requests

from dental_ai.core.model_config import dentfound_config


class DentFoundError(RuntimeError):
    pass


def health_check(endpoint: Optional[str] = None, timeout: float = 5.0) -> dict[str, Any]:
    cfg = dentfound_config()
    url = (endpoint or cfg["endpoint"]).rstrip("/")
    try:
        resp = requests.get(f"{url}/health", timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, dict) else {"ok": False}
    except Exception as exc:
        return {"ok": False, "error": str(exc), "endpoint": url}


def is_dentfound_available(endpoint: Optional[str] = None) -> bool:
    if not dentfound_config()["enabled"]:
        return False
    data = health_check(endpoint=endpoint)
    return bool(data.get("ok"))


def analyze_opg(
    image_path: str | Path,
    question: str = "",
    endpoint: Optional[str] = None,
) -> str:
    """Run OPG analysis via DentFound sidecar. Returns English clinical text."""
    cfg = dentfound_config()
    path = Path(image_path)
    if not path.is_file():
        raise DentFoundError(f"Image not found: {path}")

    url = (endpoint or cfg["endpoint"]).rstrip("/")
    q = question.strip() or cfg["default_question"]
    timeout = int(cfg["timeout_sec"])

    try:
        with path.open("rb") as fh:
            resp = requests.post(
                f"{url}/analyze",
                files={"image": (path.name, fh, "application/octet-stream")},
                data={"question": q},
                timeout=timeout,
            )
    except requests.RequestException as exc:
        raise DentFoundError(f"DentFound sidecar unreachable ({url}): {exc}") from exc

    try:
        data = resp.json()
    except ValueError as exc:
        raise DentFoundError(f"Invalid JSON from DentFound: {resp.text[:200]}") from exc

    if resp.status_code != 200 or not data.get("ok"):
        err = data.get("error") or resp.text[:300]
        raise DentFoundError(f"DentFound analysis failed: {err}")

    prediction = str(data.get("prediction", "")).strip()
    if not prediction:
        raise DentFoundError("DentFound returned empty prediction.")
    return prediction
