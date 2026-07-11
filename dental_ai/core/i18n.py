"""
dental_ai/core/i18n.py
========================
JSON-based UI translations. Default locale: ko_KR.

Override with environment variable ``DENTAL_AI_LOCALE`` (e.g. ``en_US``).
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None  # type: ignore[assignment]

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_LOCALES_DIR = _PROJECT_ROOT / "locales"
_DEFAULT_LOCALE = "ko_KR"
_FALLBACK_LOCALE = "en_US"

_strings: dict[str, Any] = {}
_current_locale: str = _DEFAULT_LOCALE


def _load_locale_file(locale: str) -> dict[str, Any]:
    path = _LOCALES_DIR / f"{locale}.json"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, val in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(val, dict):
            merged[key] = _deep_merge(merged[key], val)
        else:
            merged[key] = val
    return merged


def _lookup(key: str, data: dict[str, Any]) -> str | None:
    node: Any = data
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return str(node) if node is not None else None


@lru_cache(maxsize=1)
def _merged_catalog(locale: str) -> dict[str, Any]:
    fallback = _load_locale_file(_FALLBACK_LOCALE)
    primary = _load_locale_file(locale)
    if locale == _FALLBACK_LOCALE:
        return primary
    return _deep_merge(fallback, primary)


def init_i18n(locale: str | None = None) -> str:
    """Load translation catalog. Call once before creating UI widgets."""
    global _strings, _current_locale
    if locale is None:
        locale = os.environ.get("DENTAL_AI_LOCALE")
    if locale is None:
        locale = _locale_from_config()
    chosen = locale or _DEFAULT_LOCALE
    _current_locale = chosen
    _strings = _merged_catalog(chosen)
    return chosen


def _locale_from_config() -> str:
    cfg_path = _PROJECT_ROOT / "config" / "app.yaml"
    if yaml is None or not cfg_path.exists():
        return _DEFAULT_LOCALE
    with cfg_path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return str(data.get("locale", _DEFAULT_LOCALE))


def get_locale() -> str:
    return _current_locale


def tr(key: str, **kwargs: Any) -> str:
    """Translate *key* (dot notation). Missing keys return the key itself."""
    text = _lookup(key, _strings)
    if text is None:
        text = key
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError):
            return text
    return text


def ui_font_family() -> str:
    """Qt stylesheet font stack with Korean-friendly faces."""
    return (
        "'Pretendard', 'Noto Sans KR', 'Malgun Gothic', "
        "'Apple SD Gothic Neo', 'Segoe UI', sans-serif"
    )
