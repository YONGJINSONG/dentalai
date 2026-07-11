"""
dental_ai/core/model_config.py
================================
Load model names from config/models.yaml with optional environment overrides.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_CONFIG = _PROJECT_ROOT / "config" / "models.yaml"

_ENV_MAP = {
    "chat": "DENTAL_AI_CHAT_MODEL",
    "general": "DENTAL_AI_GENERAL_MODEL",
    "image": "DENTAL_AI_IMAGE_MODEL",
    "embedding": "DENTAL_AI_EMBED_MODEL",
}


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    if yaml is None:
        raise RuntimeError(
            "PyYAML is required to load config/models.yaml. "
            "Install with: pip install pyyaml"
        )
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Invalid models config: {path}")
    return data


@lru_cache(maxsize=1)
def load_models_config(config_path: str | None = None) -> dict[str, Any]:
    path = Path(config_path) if config_path else _DEFAULT_CONFIG
    return _load_yaml(path)


def _resolve(section: str, key: str, default: str) -> str:
    env_key = _ENV_MAP.get(section if section != "chat_custom" else "chat")
    if env_key and os.environ.get(env_key):
        return os.environ[env_key]
    cfg = load_models_config()
    if section == "chat":
        if key == "custom":
            return str(cfg.get("chat", {}).get("custom", default))
        return str(cfg.get("chat", {}).get("base", default))
    return str(cfg.get(section, default))


def chat_model() -> str:
    return _resolve("chat", "custom", "dental_assistant_ko")


def chat_base_model() -> str:
    return _resolve("chat", "base", "llama3.1:8b")


def general_model() -> str:
    return _resolve("general", "general", "llama3.1:8b")


def image_model() -> str:
    return _resolve("image", "image", "llava")


def embed_model_name() -> str:
    env = os.environ.get("DENTAL_AI_EMBED_MODEL")
    if env:
        return env
    cfg = load_models_config()
    return str(cfg.get("embedding", "all-MiniLM-L6-v2"))


def model_fallbacks() -> dict[str, list[str]]:
    cfg = load_models_config()
    fallbacks = cfg.get("fallbacks", {})
    if not isinstance(fallbacks, dict):
        return {}
    return {k: list(v) for k, v in fallbacks.items() if isinstance(v, list)}


def list_installed_ollama_models() -> set[str]:
    try:
        import ollama

        resp = ollama.list()
        models = resp.get("models", []) if isinstance(resp, dict) else getattr(resp, "models", [])
        names: set[str] = set()
        for m in models:
            name = m.get("model") if isinstance(m, dict) else getattr(m, "model", "")
            if name:
                names.add(str(name))
        return names
    except Exception:
        return set()


def _model_name_matches(candidate: str, installed: set[str]) -> bool:
    if candidate in installed:
        return True
    base = candidate.split(":")[0]
    return any(m.split(":")[0] == base for m in installed)


def _installed_name_for(candidate: str, installed: set[str]) -> str | None:
    if candidate in installed:
        return candidate
    base = candidate.split(":")[0]
    for m in installed:
        if m.split(":")[0] == base:
            return m
    return None


def model_supports_vision(name: str) -> bool:
    """True when Ollama reports vision/image capability for the model."""
    try:
        import ollama

        info = ollama.show(name)
        caps = getattr(info, "capabilities", None)
        if caps is None and isinstance(info, dict):
            caps = info.get("capabilities")
        if isinstance(caps, list):
            lowered = {str(c).lower() for c in caps}
            if "vision" in lowered or "image" in lowered:
                return True
            if "completion" in lowered and "vision" not in lowered and "image" not in lowered:
                modelinfo = getattr(info, "modelinfo", None) or {}
                if isinstance(modelinfo, dict):
                    if any("vision" in str(k).lower() for k in modelinfo):
                        return True
                return False
        modelinfo = getattr(info, "modelinfo", None) or {}
        if isinstance(modelinfo, dict):
            return any(
                "vision" in str(k).lower() or "mmproj" in str(k).lower()
                for k in modelinfo
            )
    except Exception:
        pass
    return False


def image_model_candidates() -> list[str]:
    primary = image_model()
    fallbacks = model_fallbacks().get("image", [])
    seen: set[str] = set()
    out: list[str] = []
    for name in [primary, *fallbacks]:
        if name and name not in seen:
            seen.add(name)
            out.append(name)
    return out


@lru_cache(maxsize=1)
def resolve_image_model() -> str:
    """Pick first installed model that supports image input."""
    installed = list_installed_ollama_models()
    for candidate in image_model_candidates():
        if not _model_name_matches(candidate, installed):
            continue
        resolved = _installed_name_for(candidate, installed) or candidate
        if model_supports_vision(resolved):
            return resolved
    return image_model()


def vision_model_install_hint() -> str:
    primary = image_model_candidates()[0] if image_model_candidates() else "qwen2.5vl:7b"
    return f"ollama pull {primary}"


def dentfound_config() -> dict[str, Any]:
    cfg = load_models_config()
    raw = cfg.get("dentfound", {})
    if not isinstance(raw, dict):
        raw = {}
    env_url = os.environ.get("DENTAL_AI_DENTFOUND_URL")
    env_enabled = os.environ.get("DENTAL_AI_DENTFOUND_ENABLED")
    enabled = raw.get("enabled", False)
    if env_enabled is not None:
        enabled = env_enabled.strip().lower() in ("1", "true", "yes", "on")
    return {
        "enabled": bool(enabled),
        "endpoint": env_url or str(raw.get("endpoint", "http://127.0.0.1:8765")),
        "timeout_sec": int(raw.get("timeout_sec", 120)),
        "translate_ko": bool(raw.get("translate_ko", True)),
        "auto_aspect_ratio": float(raw.get("auto_aspect_ratio", 1.35)),
        "default_question": str(
            raw.get(
                "default_question",
                "Describe the findings and impressions of this panoramic radiograph.",
            )
        ),
    }


def dentfound_enabled() -> bool:
    return dentfound_config()["enabled"]
