"""
dental_ai/ui/panels/rag_panel.py
==================================
RAG panel with persistent corpus folder and on-disk FAISS index.
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from sklearn.metrics.pairwise import cosine_similarity

from dental_ai.core.constants import (
    BORDER,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    DANGER,
    GENERAL_MODEL,
    MUTED,
    RAG_SYSTEM_PROMPT,
    RAG_TOP_K,
    SUCCESS,
    SURFACE,
    WARNING_CLR,
)
from dental_ai.core.history_store import HistoryStore
from dental_ai.core.i18n import tr
from dental_ai.core.rag_config import inbox_dir, load_rag_config
from dental_ai.core.rag_store import (
    corpus_status,
    load_index,
    needs_rebuild,
)
from dental_ai.core.wiki_retrieval import build_context
from dental_ai.core.wiki_schema import build_rag_system_prompt
from dental_ai.core.utils import heading_label
from dental_ai.ui.dialogs.wiki_lint_dialog import WikiLintDialog
from dental_ai.ui.widgets.base_session import BaseSessionTab, GenericSessionPanel
from dental_ai.ui.widgets.shared import ChatBubble
from dental_ai.workers import (
    OllamaWorker,
    RagIndexWorker,
    WikiPipelineWorker,
    get_embed_model,
)

_REASON_KEYS = {
    "no_index": "rag.corpus_pending",
    "embed_model_changed": "rag.corpus_pending",
    "chunk_settings_changed": "rag.corpus_pending",
    "files_changed": "rag.corpus_pending",
    "index_missing": "rag.corpus_pending",
}


class RagSessionTab(BaseSessionTab):
    """One Q&A session that retrieves context from a FAISS index."""

    def __init__(
        self,
        session_id: str,
        title: str,
        store: HistoryStore,
        existing_messages: Optional[list[dict]] = None,
        parent=None,
    ) -> None:
        super().__init__(
            session_id, title, store, existing_messages,
            ai_label=tr("rag.ai_label"),
            placeholder=tr("rag.placeholder"),
            parent=parent,
        )
        self._rag_data: Optional[dict] = None
        self._worker: Optional[OllamaWorker] = None
        self._current_bubble: Optional[ChatBubble] = None
        self._top_k = int(load_rag_config().get("top_k", RAG_TOP_K))
        self._build_conf_bar()

    def _build_conf_bar(self) -> None:
        conf_grp = QGroupBox(tr("rag.relevance"))
        cl = QHBoxLayout(conf_grp)
        self.conf_bar = QProgressBar()
        self.conf_bar.setRange(0, 100)
        self.conf_lbl = QLabel("—")
        cl.addWidget(self.conf_bar)
        cl.addWidget(self.conf_lbl)
        self.layout().insertWidget(self.layout().count() - 1, conf_grp)

    def set_rag_data(self, data: dict) -> None:
        self._rag_data = data

    def _on_send_clicked(self) -> None:
        q = self.input_box.text().strip()
        if not q:
            return
        if not self._rag_data or not self._rag_data.get("index"):
            QMessageBox.warning(
                self, tr("common.warning"), tr("rag.not_indexed")
            )
            return

        self.input_box.clear()
        self._set_enabled(False)

        ts = datetime.now().isoformat(timespec="seconds")
        self.messages.append({"role": "user", "content": q, "ts": ts})
        self._make_bubble("user", q, self._user_label)
        self._current_bubble = self._make_bubble(
            "assistant", tr("rag.thinking"), self._ai_label
        )
        self._maybe_compress_and_warn()

        emb = get_embed_model()
        encode_fn = lambda texts: emb.encode(texts, show_progress_bar=False)

        ctx, mts, conf = build_context(q, self._rag_data, encode_fn, self._top_k)

        if not ctx:
            if self._current_bubble:
                self._current_bubble.text_label.setText(tr("rag.no_chunks"))
            self._set_enabled(True)
            return

        conf = round(conf, 1)
        self.conf_bar.setValue(int(conf))
        if conf >= 75:
            clr, lbl = SUCCESS, tr("rag.conf_high")
        elif conf >= 50:
            clr, lbl = WARNING_CLR, tr("rag.conf_medium")
        else:
            clr, lbl = DANGER, tr("rag.conf_low")
        self.conf_bar.setStyleSheet(
            f"QProgressBar::chunk{{background:{clr};border-radius:5px;}}"
        )
        self.conf_lbl.setText(f"{conf}%  {lbl}")

        prompt = tr("rag.prompt_template", context=ctx, question=q)
        system = build_rag_system_prompt(RAG_SYSTEM_PROMPT)
        self._worker = OllamaWorker(GENERAL_MODEL, prompt, system=system)
        self._worker.result.connect(self._on_answer)
        self._worker.error.connect(self._on_error)
        self._worker.start()

    @pyqtSlot(str)
    def _on_answer(self, text: str) -> None:
        if self._current_bubble:
            self._current_bubble.text_label.setText(text)
        ts = datetime.now().isoformat(timespec="seconds")
        self.messages.append({"role": "assistant", "content": text, "ts": ts})
        self._persist()
        self._emit_token_count()
        self._set_enabled(True)
        self._current_bubble = None
        self._scroll_bottom()

    @pyqtSlot(str)
    def _on_error(self, msg: str) -> None:
        if self._current_bubble:
            self._current_bubble.text_label.setText(f"⚠️ {msg}")
            self._current_bubble.text_label.setStyleSheet(
                f"background:{DANGER}22;border:1px solid {DANGER};"
                "border-radius:10px;padding:10px 14px;"
            )
        self._set_enabled(True)


class _RagInnerPanel(GenericSessionPanel):
    def __init__(self, store: HistoryStore, parent=None) -> None:
        self._rag_data: Optional[dict] = None
        super().__init__(store, sidebar_title=tr("rag.sidebar"), parent=parent)

    def _make_tab(self, sid, title, messages) -> RagSessionTab:
        tab = RagSessionTab(sid, title, self._store, messages)
        if self._rag_data:
            tab.set_rag_data(self._rag_data)
        return tab

    def _new_session_title(self) -> str:
        return tr("rag.new_title", n=self.stack.count() + 1)

    def set_rag_data(self, data: dict) -> None:
        self._rag_data = data
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if isinstance(w, RagSessionTab):
                w.set_rag_data(data)

    def create_session(self) -> None:
        from dental_ai.core.utils import new_session_id
        sid = new_session_id()
        title = self._new_session_title()
        tab = self._add_tab(sid, title, [])
        if self._rag_data and isinstance(tab, RagSessionTab):
            tab.set_rag_data(self._rag_data)
        self._store.upsert_session(sid, title, [])
        self.session_list.setCurrentRow(self.session_list.count() - 1)


class RagSessionPanel(QWidget):
    """Corpus management strip + RAG chat sessions."""

    token_count_updated = pyqtSignal(int)

    def __init__(self, store: HistoryStore, parent=None) -> None:
        super().__init__(parent)
        self._extra_paths: list[str] = []
        self._rag_data: Optional[dict] = None
        self._iw: Optional[RagIndexWorker] = None
        self._pw: Optional[WikiPipelineWorker] = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        ctrl = QWidget()
        ctrl.setObjectName("ctrlStrip")
        ctrl.setStyleSheet(
            f"QWidget#ctrlStrip {{ background:{SURFACE};"
            f"border-bottom:1px solid {BORDER}; }}"
        )
        ctrl_lay = QVBoxLayout(ctrl)
        ctrl_lay.setContentsMargins(16, 12, 16, 10)
        ctrl_lay.setSpacing(6)

        ctrl_lay.addWidget(heading_label(tr("rag.title")))
        ctrl_lay.addWidget(QLabel(tr("rag.desc")))

        corpus_grp = QGroupBox(tr("rag.corpus_title"))
        corpus_lay = QVBoxLayout(corpus_grp)
        self.corpus_lbl = QLabel("")
        self.corpus_lbl.setWordWrap(True)
        self.corpus_lbl.setStyleSheet(f"color:{MUTED};font-size:12px;")
        corpus_lay.addWidget(self.corpus_lbl)

        btn_row = QHBoxLayout()
        self.add_btn = QPushButton(tr("rag.add_docs"))
        self.add_btn.setObjectName("secondary")
        self.add_btn.clicked.connect(self._add_to_inbox)
        self.wiki_btn = QPushButton(tr("rag.wiki_ingest"))
        self.wiki_btn.clicked.connect(self._run_wiki_pipeline)
        self.lint_btn = QPushButton(tr("rag.wiki_lint"))
        self.lint_btn.setObjectName("secondary")
        self.lint_btn.clicked.connect(self._show_lint)
        self.refresh_btn = QPushButton(tr("rag.refresh_index"))
        self.refresh_btn.clicked.connect(lambda: self._run_index(incremental=True))
        self.rebuild_btn = QPushButton(tr("rag.rebuild_index"))
        self.rebuild_btn.setObjectName("secondary")
        self.rebuild_btn.clicked.connect(lambda: self._run_index(incremental=False))
        btn_row.addWidget(self.add_btn)
        btn_row.addWidget(self.wiki_btn)
        btn_row.addWidget(self.lint_btn)
        btn_row.addWidget(self.refresh_btn)
        btn_row.addWidget(self.rebuild_btn)
        corpus_lay.addLayout(btn_row)

        self.ingest_bar = QProgressBar()
        self.ingest_bar.setRange(0, 100)
        self.ingest_bar.setVisible(False)
        corpus_lay.addWidget(self.ingest_bar)
        ctrl_lay.addWidget(corpus_grp)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(f"color:{MUTED};font-size:12px;")
        ctrl_lay.addWidget(self.status_lbl)
        outer.addWidget(ctrl)

        self._session_panel = _RagInnerPanel(store)
        self._session_panel.token_count_updated.connect(self.token_count_updated)
        outer.addWidget(self._session_panel, stretch=1)

        self._refresh_corpus_label()
        self._try_startup_load()

    def _refresh_corpus_label(self) -> None:
        st = corpus_status()
        if st["corpus_count"] == 0:
            self.corpus_lbl.setText(tr("rag.corpus_empty"))
            return
        files = ", ".join(st["corpus_files"][:8])
        if len(st["corpus_files"]) > 8:
            files += " ..."
        pdf_n = st.get("pdf_count", 0)
        md_n = st.get("md_count", 0)
        if pdf_n and md_n:
            self.corpus_lbl.setText(
                tr(
                    "rag.corpus_list_mixed",
                    pdf_count=pdf_n,
                    md_count=md_n,
                    files=files,
                )
            )
        elif md_n:
            self.corpus_lbl.setText(
                tr("rag.corpus_list_md", count=md_n, files=files)
            )
        else:
            self.corpus_lbl.setText(
                tr("rag.corpus_list", count=pdf_n, files=files)
            )

    def _set_indexing(self, active: bool) -> None:
        self.refresh_btn.setEnabled(not active)
        self.rebuild_btn.setEnabled(not active)
        self.add_btn.setEnabled(not active)
        self.wiki_btn.setEnabled(not active)
        self.lint_btn.setEnabled(not active)
        self.ingest_bar.setVisible(active)

    def _try_startup_load(self) -> None:
        cfg = load_rag_config()
        if cfg.get("auto_reindex_on_startup") and needs_rebuild()[0]:
            self._run_index(incremental=True)
            return
        if not cfg.get("auto_load_on_startup", True):
            return
        data = load_index()
        if data:
            self._apply_rag_data(data, tr("rag.loaded_disk"))
        elif needs_rebuild()[0]:
            rebuild, reason = needs_rebuild()
            self.status_lbl.setText(
                tr("rag.corpus_pending", reason=reason)
            )

    def _apply_rag_data(self, data: dict, status_msg: str) -> None:
        self._rag_data = data
        self._session_panel.set_rag_data(data)
        cs = data.get("chunk_size", CHUNK_SIZE)
        co = data.get("chunk_overlap", CHUNK_OVERLAP)
        self.status_lbl.setText(
            status_msg
            + " "
            + tr(
                "rag.indexed",
                files=corpus_status()["corpus_count"],
                chunks=len(data["chunks"]),
                size=cs,
                overlap=co,
            )
        )
        self._refresh_corpus_label()

    def _add_to_inbox(self) -> None:
        ps, _ = QFileDialog.getOpenFileNames(
            self, tr("rag.open_dialog"), "", tr("common.rag_corpus_filter")
        )
        if not ps:
            return
        inbox_dir().mkdir(parents=True, exist_ok=True)
        for p in ps:
            src = Path(p)
            dest = inbox_dir() / src.name
            if dest.exists():
                stem, suffix = dest.stem, dest.suffix
                n = 1
                while dest.exists():
                    dest = inbox_dir() / f"{stem}_{n}{suffix}"
                    n += 1
            shutil.copy2(src, dest)
        self._extra_paths.extend(ps)
        self._refresh_corpus_label()
        cfg = load_rag_config()
        if cfg.get("auto_wiki_ingest_on_upload"):
            self._run_wiki_pipeline()
        else:
            self._run_index(incremental=True)

    def _run_wiki_pipeline(self) -> None:
        st = corpus_status()
        if st["pdf_count"] == 0 and st["inbox_count"] == 0:
            QMessageBox.warning(self, tr("common.warning"), tr("rag.no_pdf_for_wiki"))
            return
        self.status_lbl.setText(tr("rag.wiki_ingesting"))
        self._set_indexing(True)
        self.ingest_bar.setValue(0)
        self._pw = WikiPipelineWorker(
            force_wiki=False,
            incremental_index=True,
            extra_paths=self._extra_paths,
        )
        self._pw.progress.connect(self._on_wiki_progress)
        self._pw.done.connect(self._on_indexed)
        self._pw.error.connect(self._on_index_error)
        self._pw.start()

    @pyqtSlot(str, int, int)
    def _on_wiki_progress(self, name: str, cur: int, total: int) -> None:
        pct = int(cur / max(total, 1) * 100)
        self.ingest_bar.setValue(pct)
        self.status_lbl.setText(tr("rag.wiki_progress", file=name, cur=cur, total=total))

    def _show_lint(self) -> None:
        dlg = WikiLintDialog(self)
        dlg.exec()

    def _run_index(self, incremental: bool) -> None:
        st = corpus_status()
        if st["corpus_count"] == 0 and st["inbox_count"] == 0 and not self._extra_paths:
            QMessageBox.warning(
                self, tr("common.warning"), tr("rag.no_corpus")
            )
            return
        self.status_lbl.setText(tr("rag.indexing"))
        self._set_indexing(True)
        self._iw = RagIndexWorker(
            extra_paths=self._extra_paths,
            incremental=incremental,
            import_inbox=True,
        )
        self._iw.done.connect(self._on_indexed)
        self._iw.error.connect(self._on_index_error)
        self._iw.start()

    @pyqtSlot(dict)
    def _on_indexed(self, data: dict) -> None:
        self._extra_paths = []
        self._set_indexing(False)
        self.ingest_bar.setValue(100)
        self._apply_rag_data(data, "")

    def _on_index_error(self, msg: str) -> None:
        self._set_indexing(False)
        self.status_lbl.setText(f"⚠️ {msg}")

    def restore_session(self, sid: str, msg_index: int) -> None:
        self._session_panel.restore_session(sid, msg_index)

    def export_current(self) -> None:
        self._session_panel.export_current()
