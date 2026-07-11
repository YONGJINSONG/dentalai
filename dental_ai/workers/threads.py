"""
dental_ai/workers/threads.py
==============================
All QThread worker classes — each encapsulates one async operation so the
Qt event loop is never blocked.

Workers
-------
ChatWorker          — streaming chat via Ollama
OllamaWorker        — single-shot Ollama chat (no streaming)
FetchWebWorker      — HTTP fetch + BeautifulSoup text extraction
RagIndexWorker      — PDF/Markdown chunking + FAISS index construction
ImageAnalysisWorker — multimodal image analysis via Ollama
"""

import base64
from pathlib import Path
from typing import Optional

import numpy as np
import ollama
import requests
from bs4 import BeautifulSoup
from PyQt6.QtCore import QThread, pyqtSignal
from sentence_transformers import SentenceTransformer

from dental_ai.core.constants import (
    GENERAL_MODEL,
    IMAGE_SYSTEM_PROMPT,
    MAX_CONTEXT_CHARS,
)

# ── Singleton sentence-transformer model ──────────────────────────────────────
from dental_ai.core.constants import EMBED_MODEL_NAME

_embed_model: Optional[SentenceTransformer] = None
_embed_model_name: Optional[str] = None


def get_embed_model() -> SentenceTransformer:
    """Return the shared :class:`SentenceTransformer` instance (lazy init)."""
    global _embed_model, _embed_model_name
    if _embed_model is None or _embed_model_name != EMBED_MODEL_NAME:
        _embed_model = SentenceTransformer(EMBED_MODEL_NAME)
        _embed_model_name = EMBED_MODEL_NAME
    return _embed_model


def reset_embed_model() -> None:
    """Clear cached embedder (e.g. after model config change)."""
    global _embed_model, _embed_model_name
    _embed_model = None
    _embed_model_name = None


# ── Workers ───────────────────────────────────────────────────────────────────

class ChatWorker(QThread):
    """Streams tokens from an Ollama chat call."""

    token_received = pyqtSignal(str)
    finished       = pyqtSignal(str)
    error          = pyqtSignal(str)

    def __init__(self, model: str, messages: list[dict]) -> None:
        super().__init__()
        self.model    = model
        self.messages = messages

    def run(self) -> None:
        full = ""
        try:
            stream = ollama.chat(
                model=self.model, messages=self.messages, stream=True
            )
            for chunk in stream:
                token = chunk["message"]["content"]
                full += token
                self.token_received.emit(token)
        except ollama.ResponseError as exc:
            self.error.emit(f"Model error: {exc.error}")
            return
        except Exception as exc:
            self.error.emit(str(exc))
            return
        self.finished.emit(full)


class OllamaWorker(QThread):
    """Single-shot (non-streaming) Ollama chat call."""

    result = pyqtSignal(str)
    error  = pyqtSignal(str)

    def __init__(
        self,
        model: str,
        prompt: str,
        system: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.model  = model
        self.prompt = prompt
        self.system = system

    def run(self) -> None:
        try:
            messages: list[dict] = []
            if self.system:
                messages.append({"role": "system", "content": self.system})
            messages.append({"role": "user", "content": self.prompt})
            resp = ollama.chat(model=self.model, messages=messages)
            self.result.emit(resp["message"]["content"])
        except Exception as exc:
            self.error.emit(str(exc))


class FetchWebWorker(QThread):
    """Fetch a URL, extract paragraph text with BeautifulSoup."""

    result = pyqtSignal(str)
    error  = pyqtSignal(str)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; DentalAI/1.0)"}
            r = requests.get(self.url, headers=headers, timeout=15)
            r.raise_for_status()
            soup = BeautifulSoup(r.text, "html.parser")
            main = soup.find("article") or soup.find("main") or soup
            text = " ".join(
                p.get_text(" ", strip=True) for p in main.find_all("p")
            )
            self.result.emit(text[:MAX_CONTEXT_CHARS])
        except requests.exceptions.Timeout:
            self.error.emit("Request timed out.")
        except requests.exceptions.HTTPError as exc:
            self.error.emit(f"HTTP error: {exc}")
        except Exception as exc:
            self.error.emit(str(exc))


class RagIndexWorker(QThread):
    """
    Build or update the RAG index from corpus PDF/Markdown and optional extra paths.

    Emits ``done(dict)`` with keys:
        chunks, metadata, index, embeddings, chunk_size, chunk_overlap
    """

    done  = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        extra_paths: Optional[list[str]] = None,
        incremental: bool = True,
        import_inbox: bool = True,
    ) -> None:
        super().__init__()
        self.extra_paths = extra_paths or []
        self.incremental = incremental
        self.import_inbox = import_inbox

    def run(self) -> None:
        try:
            from dental_ai.core.rag_config import load_rag_config
            from dental_ai.core.rag_store import (
                all_indexable_files,
                build_rag_data,
                import_inbox_to_corpus,
                load_index,
                save_index,
            )

            if self.import_inbox:
                import_inbox_to_corpus()

            cfg = load_rag_config()
            if cfg.get("enrich_index_on_reindex", True):
                try:
                    from dental_ai.core.wiki_index import refresh_index
                    refresh_index(enrich=cfg.get("auto_enrich_index", True))
                except Exception:
                    pass

            paths = all_indexable_files(self.extra_paths)
            if not paths:
                self.error.emit("No indexable files in corpus.")
                return

            model = get_embed_model()
            existing = load_index() if self.incremental else None

            def encode(texts: list[str]) -> np.ndarray:
                return model.encode(texts, show_progress_bar=False)

            rag_data = build_rag_data(
                paths,
                encode,
                existing=existing,
                incremental=self.incremental and existing is not None,
            )

            if not rag_data.get("chunks"):
                self.error.emit("No readable text found.")
                return

            save_index(rag_data, paths)
            try:
                from dental_ai.core.wiki_graph import rebuild_wiki_graph
                rebuild_wiki_graph()
            except Exception:
                pass
            self.done.emit(rag_data)
        except Exception as exc:
            self.error.emit(str(exc))


class WikiIngestWorker(QThread):
    """Two-step LLM wiki ingest from PDF sources, then RAG index rebuild."""

    progress = pyqtSignal(str, int, int)
    done = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        force: bool = False,
        incremental_index: bool = True,
        extra_paths: Optional[list[str]] = None,
    ) -> None:
        super().__init__()
        self.force = force
        self.incremental_index = incremental_index
        self.extra_paths = extra_paths or []

    def run(self) -> None:
        try:
            from dental_ai.core.wiki_ingest import ingest_all_sources
            from dental_ai.core.rag_store import (
                all_indexable_files,
                build_rag_data,
                import_inbox_to_corpus,
                load_index,
                save_index,
            )
            from dental_ai.core.wiki_graph import rebuild_wiki_graph

            def _cb(name: str, cur: int, total: int) -> None:
                self.progress.emit(name, cur, total)

            ingest_all_sources(force=self.force, progress_cb=_cb)
            import_inbox_to_corpus()
            paths = all_indexable_files(self.extra_paths)
            if not paths:
                self.error.emit("No indexable files in corpus.")
                return

            model = get_embed_model()
            existing = load_index() if self.incremental_index else None

            def encode(texts: list[str]) -> np.ndarray:
                return model.encode(texts, show_progress_bar=False)

            rag_data = build_rag_data(
                paths,
                encode,
                existing=existing,
                incremental=self.incremental_index and existing is not None,
            )
            if not rag_data.get("chunks"):
                self.error.emit("No readable text found.")
                return
            save_index(rag_data, paths)
            rebuild_wiki_graph()
            self.done.emit(rag_data)
        except Exception as exc:
            self.error.emit(str(exc))


class WikiPipelineWorker(QThread):
    """Wiki ingest then RAG index rebuild."""

    progress = pyqtSignal(str, int, int)
    done = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        force_wiki: bool = False,
        incremental_index: bool = True,
        extra_paths: Optional[list[str]] = None,
    ) -> None:
        super().__init__()
        self.force_wiki = force_wiki
        self.incremental_index = incremental_index
        self.extra_paths = extra_paths or []

    def run(self) -> None:
        try:
            from dental_ai.core.wiki_ingest import ingest_all_sources
            from dental_ai.core.rag_store import (
                all_indexable_files,
                build_rag_data,
                import_inbox_to_corpus,
                load_index,
                save_index,
            )
            from dental_ai.core.wiki_graph import rebuild_wiki_graph

            def _cb(name: str, cur: int, total: int) -> None:
                self.progress.emit(name, cur, total)

            ingest_all_sources(force=self.force_wiki, progress_cb=_cb)
            import_inbox_to_corpus()
            paths = all_indexable_files(self.extra_paths)
            if not paths:
                self.error.emit("No indexable files in corpus.")
                return

            model = get_embed_model()
            existing = load_index() if self.incremental_index else None

            def encode(texts: list[str]) -> np.ndarray:
                return model.encode(texts, show_progress_bar=False)

            rag_data = build_rag_data(
                paths,
                encode,
                existing=existing,
                incremental=self.incremental_index and existing is not None,
            )
            if not rag_data.get("chunks"):
                self.error.emit("No readable text found.")
                return
            save_index(rag_data, paths)
            rebuild_wiki_graph()
            self.done.emit(rag_data)
        except Exception as exc:
            self.error.emit(str(exc))


class ImageAnalysisWorker(QThread):
    """
    Image analysis with hybrid routing:
    - OPG / auto-wide panoramics -> DentFound sidecar (if enabled)
    - Otherwise -> Ollama vision model
    """

    result = pyqtSignal(str)
    error  = pyqtSignal(str)

    def __init__(
        self,
        messages: list[dict],
        image_mode: str = "auto",
    ) -> None:
        super().__init__()
        self.messages = messages
        self.image_mode = image_mode

    def _latest_image_path(self) -> str:
        for m in reversed(self.messages):
            if m.get("role") == "user":
                p = m.get("image_path", "")
                if p and Path(p).exists():
                    return p
        return ""

    def _latest_user_question(self) -> str:
        for m in reversed(self.messages):
            if m.get("role") == "user" and m.get("content"):
                return str(m["content"]).strip()
        return ""

    def _run_dentfound(self, image_path: str, question: str) -> str:
        from dental_ai.core.dentfound_client import analyze_opg
        from dental_ai.core.image_engine import format_dentfound_response

        english = analyze_opg(image_path, question=question)
        return format_dentfound_response(english, user_question=question)

    def _run_ollama(self) -> str:
        from dental_ai.core.model_config import (
            model_supports_vision,
            resolve_image_model,
            vision_model_install_hint,
        )
        from dental_ai.core.i18n import tr

        model = resolve_image_model()
        if not model_supports_vision(model):
            hint = vision_model_install_hint()
            raise RuntimeError(tr("image.vision_unsupported", model=model, hint=hint))

        ollama_msgs = [{"role": "system", "content": IMAGE_SYSTEM_PROMPT}]
        for m in self.messages:
            msg: dict = {"role": m["role"], "content": m["content"]}
            img_path = m.get("image_path", "")
            if m["role"] == "user" and img_path and Path(img_path).exists():
                img_data = Path(img_path).read_bytes()
                msg["images"] = [base64.b64encode(img_data).decode("utf-8")]
            ollama_msgs.append(msg)

        resp = ollama.chat(model=model, messages=ollama_msgs)
        return resp["message"]["content"]

    def run(self) -> None:
        try:
            from dental_ai.core.i18n import tr
            from dental_ai.core.image_engine import (
                engine_display_name,
                resolve_image_engine,
            )

            image_path = self._latest_image_path()
            if not image_path:
                self.error.emit(tr("image.no_image_warn"))
                return

            question = self._latest_user_question()
            engine = resolve_image_engine(image_path, self.image_mode)

            if engine == "dentfound":
                try:
                    text = self._run_dentfound(image_path, question)
                    badge = engine_display_name("dentfound")
                    self.result.emit(f"*{badge}*\n\n{text}")
                    return
                except Exception as exc:
                    # Fallback to Ollama when sidecar fails
                    text = self._run_ollama()
                    note = tr("image.dentfound_fallback", error=str(exc))
                    self.result.emit(f"{note}\n\n{text}")
                    return

            text = self._run_ollama()
            badge = engine_display_name("ollama")
            self.result.emit(f"*{badge}*\n\n{text}")
        except FileNotFoundError as exc:
            self.error.emit(f"Image file not found: {exc.filename}")
        except ollama.ResponseError as exc:
            err = str(getattr(exc, "error", exc))
            if "image input is not supported" in err or "mmproj" in err.lower():
                from dental_ai.core.model_config import (
                    resolve_image_model,
                    vision_model_install_hint,
                )
                from dental_ai.core.i18n import tr

                self.error.emit(
                    tr(
                        "image.vision_unsupported",
                        model=resolve_image_model(),
                        hint=vision_model_install_hint(),
                    )
                )
            else:
                self.error.emit(f"Model error: {exc.error}")
        except Exception as exc:
            self.error.emit(str(exc))
