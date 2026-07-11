"""
dental_ai/ui/panels/web_panel.py
==================================
Website Summary panel — fetch a URL, extract paragraphs, summarise with Ollama.
"""

from typing import Optional

from PyQt6.QtCore import pyqtSlot
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from dental_ai.core.constants import GENERAL_MODEL
from dental_ai.core.i18n import tr
from dental_ai.core.utils import heading_label
from dental_ai.workers import FetchWebWorker, OllamaWorker


class WebsiteSummaryPanel(QWidget):
    """Paste any public URL → fetch → summarise."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)

        lay.addWidget(heading_label(tr("web.title")))
        lay.addWidget(QLabel(tr("web.desc")))

        row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(tr("web.url_ph"))
        self.url_input.returnPressed.connect(self._fetch)
        fb = QPushButton(tr("web.fetch"))
        fb.clicked.connect(self._fetch)
        row.addWidget(self.url_input)
        row.addWidget(fb)
        lay.addLayout(row)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setPlaceholderText(tr("web.output_ph"))
        lay.addWidget(self.output)

        self._fw: Optional[FetchWebWorker] = None
        self._lw: Optional[OllamaWorker]   = None

    def _fetch(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, tr("common.warning"), tr("web.no_url"))
            return
        if not url.startswith(("http://", "https://")):
            QMessageBox.warning(self, tr("common.warning"), tr("web.invalid_url"))
            return
        self.output.setText(tr("web.fetching"))
        self._fw = FetchWebWorker(url)
        self._fw.result.connect(self._on_fetched)
        self._fw.error.connect(lambda e: self.output.setText(f"⚠️ {e}"))
        self._fw.start()

    @pyqtSlot(str)
    def _on_fetched(self, text: str) -> None:
        if not text.strip():
            self.output.setText(tr("web.no_text"))
            return
        self.output.setText(tr("web.analysing"))
        self._lw = OllamaWorker(
            GENERAL_MODEL,
            tr("web.prompt_template", text=text),
        )
        self._lw.result.connect(lambda t: self.output.setText(t))
        self._lw.error.connect(lambda e: self.output.setText(f"⚠️ {e}"))
        self._lw.start()
