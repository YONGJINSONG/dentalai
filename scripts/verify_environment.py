#!/usr/bin/env python3
"""
Verify Phase 0 environment: Python, dependencies, Ollama, and configured models.

Usage:
    python scripts/verify_environment.py
    python scripts/verify_environment.py --create-chat-model
"""

from __future__ import annotations

import argparse
import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REQUIRED_PACKAGES = [
    "PyQt6",
    "ollama",
    "faiss",
    "numpy",
    "pandas",
    "pdfplumber",
    "requests",
    "bs4",
    "reportlab",
    "sentence_transformers",
    "sklearn",
    "matplotlib",
    "openpyxl",
    "lxml",
    "cryptography",
    "yaml",
    "networkx",
]

OPTIONAL_PACKAGES = [
    ("community", "python-louvain"),
    ("PyQt6.QtWebEngineWidgets", "PyQt6-WebEngine"),
]


def check_python() -> tuple[bool, str]:
    v = sys.version_info
    ok = v >= (3, 10)
    return ok, f"{v.major}.{v.minor}.{v.micro}"


def check_imports() -> list[tuple[str, bool, str]]:
    results = []
    mapping = {
        "bs4": "beautifulsoup4",
        "sklearn": "scikit-learn",
        "yaml": "pyyaml",
        "faiss": "faiss-cpu",
    }
    for mod in REQUIRED_PACKAGES:
        try:
            importlib.import_module(mod)
            results.append((mapping.get(mod, mod), True, ""))
        except ImportError as exc:
            results.append((mapping.get(mod, mod), False, str(exc)))
    for mod, label in OPTIONAL_PACKAGES:
        try:
            importlib.import_module(mod)
            results.append((label, True, ""))
        except ImportError as exc:
            results.append((label, False, str(exc)))
    return results


def ollama_list() -> list[str]:
    try:
        proc = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    names: list[str] = []
    for line in proc.stdout.strip().splitlines()[1:]:
        if line.strip():
            names.append(line.split()[0])
    return names


def model_installed(name: str, installed: set[str]) -> bool:
    """Match Ollama model names with or without :latest tag."""
    if name in installed:
        return True
    base = name.split(":")[0]
    return any(m.split(":")[0] == base for m in installed)


def first_available(candidates: list[str], installed: set[str]) -> str | None:
    for name in candidates:
        if model_installed(name, installed):
            return name
    return None


def create_chat_model(base_model: str, custom_name: str, modelfile: Path) -> bool:
    if not modelfile.exists():
        print(f"  [FAIL] Modelfile not found: {modelfile}")
        return False
    try:
        subprocess.run(
            ["ollama", "create", custom_name, "-f", str(modelfile)],
            check=True,
            timeout=600,
        )
        print(f"  [OK] Created custom model: {custom_name} (from {base_model})")
        return True
    except subprocess.CalledProcessError as exc:
        print(f"  [FAIL] ollama create failed: {exc}")
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Dental AI Phase 0 setup")
    parser.add_argument(
        "--create-chat-model",
        action="store_true",
        help="Create dental_assistant_ko from modelfile if base model exists",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print machine-readable summary",
    )
    parser.add_argument(
        "--build-rag-index",
        action="store_true",
        help="Build RAG index from data/rag_corpus/ if needed",
    )
    args = parser.parse_args()

    from dental_ai.core.model_config import (
        chat_base_model,
        chat_model,
        general_model,
        image_model,
        model_fallbacks,
        model_supports_vision,
        resolve_image_model,
    )

    report: dict = {"ok": True, "checks": {}}

    py_ok, py_ver = check_python()
    report["checks"]["python"] = {"ok": py_ok, "version": py_ver}
    if not py_ok:
        report["ok"] = False

    imports = check_imports()
    optional_labels = {label for _, label in OPTIONAL_PACKAGES}
    missing = [name for name, ok, _ in imports if not ok and name not in optional_labels]
    optional_missing = [name for name, ok, _ in imports if not ok and name in optional_labels]
    report["checks"]["packages"] = {
        "ok": len(missing) == 0,
        "missing": missing,
    }
    if missing:
        report["ok"] = False

    report["checks"]["wiki_packages"] = {
        "ok": len(optional_missing) == 0,
        "missing": optional_missing,
    }

    installed = set(ollama_list())
    report["checks"]["ollama"] = {
        "ok": bool(installed) or subprocess.run(
            ["ollama", "--version"], capture_output=True
        ).returncode == 0,
        "models": sorted(installed),
    }

    fallbacks = model_fallbacks()
    chat_base = chat_base_model()
    chat_custom = chat_model()
    general = general_model()
    image = image_model()

    def resolve(primary: str, fb_key: str) -> tuple[str, bool]:
        if model_installed(primary, installed):
            return primary, True
        alt = first_available(fallbacks.get(fb_key, []), installed)
        if alt and model_installed(alt, installed):
            return alt, True
        if alt:
            return alt, False
        return primary, False

    resolved_chat_base, chat_base_ok = resolve(chat_base, "chat_base")
    resolved_general, general_ok = resolve(general, "general")
    resolved_image = resolve_image_model()
    image_ok = model_installed(resolved_image, installed) and model_supports_vision(
        resolved_image
    )
    chat_custom_ok = model_installed(chat_custom, installed)

    if args.create_chat_model and not chat_custom_ok and chat_base_ok:
        modelfile = ROOT / "dental_ai" / "system_prompt" / "dental_assistant_ko.modelfile"
        if create_chat_model(resolved_chat_base, chat_custom, modelfile):
            installed = set(ollama_list())
            chat_custom_ok = model_installed(chat_custom, installed)

    models_ok = chat_custom_ok and general_ok and image_ok
    report["checks"]["models"] = {
        "ok": models_ok,
        "configured": {
            "chat": chat_custom,
            "chat_base": chat_base,
            "general": general,
            "image": image,
        },
        "resolved": {
            "chat_custom": {"name": chat_custom, "available": chat_custom_ok},
            "chat_base": {"name": resolved_chat_base, "available": chat_base_ok},
            "general": {"name": resolved_general, "available": general_ok},
            "image": {"name": resolved_image, "available": image_ok},
        },
        "notes": [
            "Image analysis requires an Ollama vision model (e.g. qwen2.5vl:7b).",
            "Community Qwen2.5-VL GGUFs without mmproj cannot accept images.",
        ],
    }
    if not models_ok:
        report["ok"] = False

    from dental_ai.core.rag_store import corpus_status
    from dental_ai.core.wiki_schema import list_wiki_pages
    from dental_ai.core.wiki_graph import load_wiki_graph, rebuild_wiki_graph
    from dental_ai.core.wiki_lint import lint_summary

    rag_st = corpus_status()
    rag_ok = rag_st["corpus_count"] > 0
    report["checks"]["rag"] = {
        "ok": rag_ok,
        "corpus_count": rag_st["corpus_count"],
        "pdf_count": rag_st.get("pdf_count", 0),
        "md_count": rag_st.get("md_count", 0),
        "inbox_count": rag_st["inbox_count"],
        "indexed": rag_st["indexed"],
        "needs_rebuild": rag_st["needs_rebuild"],
        "total_chunks": rag_st["total_chunks"],
        "embed_model": rag_st["embed_model"],
        "files": rag_st["corpus_files"],
        "pdf_files": rag_st.get("pdf_files", []),
        "md_files": rag_st.get("md_files", []),
    }

    wiki_pages = list_wiki_pages(include_system=True)
    graph_data = load_wiki_graph()
    if graph_data is None and wiki_pages:
        try:
            graph_data = rebuild_wiki_graph()
        except Exception:
            graph_data = None
    lint = lint_summary()
    report["checks"]["wiki"] = {
        "wiki_page_count": len(wiki_pages),
        "graph_node_count": len(graph_data.get("nodes", [])) if graph_data else 0,
        "graph_edge_count": len(graph_data.get("edges", [])) if graph_data else 0,
        "lint_issue_count": lint["issue_count"],
        "lint_by_rule": lint.get("by_rule", {}),
    }
    # RAG corpus is optional for app run; warn only

    if args.build_rag_index and rag_st["corpus_count"] > 0:
        from dental_ai.core.rag_store import all_indexable_files, build_rag_data, save_index
        from dental_ai.workers.threads import get_embed_model

        paths = all_indexable_files()
        model = get_embed_model()
        data = build_rag_data(
            paths,
            lambda t: model.encode(t, show_progress_bar=False),
            incremental=False,
        )
        if data.get("chunks"):
            save_index(data, paths)
            try:
                rebuild_wiki_graph()
            except Exception:
                pass
            rag_st = corpus_status()
            report["checks"]["rag"].update({
                "indexed": rag_st["indexed"],
                "total_chunks": rag_st["total_chunks"],
                "needs_rebuild": rag_st["needs_rebuild"],
            })

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 1

    print("=" * 60)
    print("Dental AI - Phase 0 Environment Check")
    print("=" * 60)

    status = "OK" if py_ok else "FAIL"
    print(f"[{status}] Python {py_ver} (requires 3.10+)")

    for name, ok, err in imports:
        status = "OK" if ok else "FAIL"
        suffix = f" - {err}" if err else ""
        print(f"[{status}] package: {name}{suffix}")

    ollama_ok = report["checks"]["ollama"]["ok"]
    print(f"[{'OK' if ollama_ok else 'FAIL'}] Ollama ({len(installed)} models installed)")

    for key, info in report["checks"]["models"]["resolved"].items():
        status = "OK" if info["available"] else "MISSING"
        print(f"[{status}] model {key}: {info['name']}")

    rag = report["checks"]["rag"]
    rag_status = "OK" if rag["corpus_count"] > 0 else "WARN"
    print(
        f"[{rag_status}] RAG corpus: PDF {rag.get('pdf_count', 0)} + MD {rag.get('md_count', 0)}, "
        f"indexed={rag['indexed']}, chunks={rag['total_chunks']}"
    )
    if rag.get("needs_rebuild") and rag["corpus_count"] > 0:
        print("  Tip: run with --build-rag-index or Refresh in the app")

    wiki = report["checks"].get("wiki", {})
    wiki_pkg = report["checks"].get("wiki_packages", {})
    wiki_pkg_status = "OK" if wiki_pkg.get("ok", True) else "WARN"
    print(
        f"[{wiki_pkg_status}] Wiki packages: "
        + (", ".join(wiki_pkg.get("missing", [])) or "all present")
    )
    print(
        f"[OK] Wiki: pages={wiki.get('wiki_page_count', 0)}, "
        f"graph_nodes={wiki.get('graph_node_count', 0)}, "
        f"lint_issues={wiki.get('lint_issue_count', 0)}"
    )

    if not chat_custom_ok and chat_base_ok:
        print(
            "\nTip: run with --create-chat-model to build dental_assistant_ko:"
        )
        print("  python scripts/verify_environment.py --create-chat-model")

    if not image_ok:
        from dental_ai.core.model_config import vision_model_install_hint

        print("\nTip: install a vision model for image analysis:")
        print(f"  {vision_model_install_hint()}")

    from dental_ai.core.model_config import dentfound_config
    from dental_ai.core.dentfound_client import health_check

    df_cfg = dentfound_config()
    df_health = health_check() if df_cfg.get("enabled") else {"ok": False, "skipped": True}
    report["checks"]["dentfound"] = {
        "enabled": df_cfg.get("enabled", False),
        "endpoint": df_cfg.get("endpoint"),
        "ok": bool(df_health.get("ok")),
        "error": df_health.get("error", ""),
    }
    df_status = "OK" if df_health.get("ok") else ("SKIP" if not df_cfg.get("enabled") else "WARN")
    print(
        f"[{df_status}] DentFound sidecar: enabled={df_cfg.get('enabled')}, "
        f"endpoint={df_cfg.get('endpoint')}, ok={df_health.get('ok')}"
    )
    if df_cfg.get("enabled") and not df_health.get("ok"):
        print("  Tip: run scripts/setup_dentfound.sh and scripts/dentfound_server.py in WSL2")

    if missing:
        print("\nInstall missing packages:")
        print("  pip install -r requirements.txt")

    print("\n" + ("All checks passed." if report["ok"] else "Some checks failed."))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
