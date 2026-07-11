"""
dental_ai/ui/panels/pdf_panel.py
==================================
PDF Summary panel — extract text from a PDF and summarise it with Ollama.
"""

from typing import Optional

import pdfplumber
from PyQt6.QtCore import pyqtSlot
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from dental_ai.core.constants import GENERAL_MODEL, MAX_CONTEXT_CHARS
from dental_ai.core.i18n import tr
from dental_ai.core.utils import heading_label
from dental_ai.workers import OllamaWorker

_LENGTH_KEYS = ("short", "medium", "detailed")
_LENGTH_INSTRUCTIONS = {
    "short":    "1-2개의 짧은 문단으로",
    "medium":   "3-4개 문단으로",
    "detailed": "핵심 항목을 나눈 상세한 형식으로",
}


class PdfSummaryPanel(QWidget):
    """Upload a PDF, choose length/focus, click Summarise."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)

        lay.addWidget(heading_label(tr("pdf.title")))
        lay.addWidget(QLabel(tr("pdf.desc")))

        row = QHBoxLayout()
        self.path_lbl = QLineEdit()
        self.path_lbl.setReadOnly(True)
        self.path_lbl.setPlaceholderText(tr("pdf.no_file"))
        b = QPushButton(tr("pdf.browse"))
        b.clicked.connect(self._browse)
        row.addWidget(self.path_lbl)
        row.addWidget(b)
        lay.addLayout(row)

        opt = QHBoxLayout()
        self.length_combo = QComboBox()
        for key in _LENGTH_KEYS:
            self.length_combo.addItem(tr(f"pdf.length_{key}"), key)
        self.focus_input = QLineEdit()
        self.focus_input.setPlaceholderText(tr("pdf.focus_ph"))
        opt.addWidget(QLabel(tr("pdf.length")))
        opt.addWidget(self.length_combo)
        opt.addSpacing(16)
        opt.addWidget(QLabel(tr("pdf.focus")))
        opt.addWidget(self.focus_input)
        lay.addLayout(opt)

        self.sum_btn = QPushButton(tr("pdf.summarise"))
        self.sum_btn.clicked.connect(self._summarise)
        lay.addWidget(self.sum_btn)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText(tr("pdf.output_ph"))
        lay.addWidget(self.output)

        self._pdf_text = ""
        self._worker: Optional[OllamaWorker] = None

    def _browse(self) -> None:
        p, _ = QFileDialog.getOpenFileName(
            self, tr("pdf.open_dialog"), "", tr("common.pdf_filter")
        )
        if not p:
            return
        self.path_lbl.setText(p)
        try:
            with pdfplumber.open(p) as pdf:
                text = "".join(pg.extract_text() or "" for pg in pdf.pages)
            if not text.strip():
                QMessageBox.warning(
                    self, tr("common.warning"), tr("pdf.no_text")
                )
                return
            self._pdf_text = text
            self.output.setPlaceholderText(
                tr("pdf.extracted", count=len(text))
            )
        except Exception as exc:
            QMessageBox.critical(self, tr("common.error"), str(exc))

    def _summarise(self) -> None:
        if not self._pdf_text:
            QMessageBox.warning(self, tr("common.warning"), tr("pdf.no_pdf"))
            return

        key = self.length_combo.currentData()
        instr = _LENGTH_INSTRUCTIONS.get(key, _LENGTH_INSTRUCTIONS["medium"])
        focus = self.focus_input.text().strip()
        fc = f" 특히 다음에 집중: {focus}." if focus else ""
        prompt = tr(
            "pdf.prompt_template",
            instruction=instr,
            focus=fc,
            text=self._pdf_text[:MAX_CONTEXT_CHARS],
        )

        self.sum_btn.setEnabled(False)
        self.output.setText(tr("pdf.summarising"))

        self._worker = OllamaWorker(GENERAL_MODEL, prompt)
        self._worker.result.connect(
            lambda t: (self.output.setText(t), self.sum_btn.setEnabled(True))
        )
        self._worker.error.connect(
            lambda e: (
                self.output.setText(f"⚠️ {e}"),
                self.sum_btn.setEnabled(True),
            )
        )
        self._worker.start()
