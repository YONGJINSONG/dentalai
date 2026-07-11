"""
dental_ai/ui/dialogs/wiki_lint_dialog.py
==========================================
Dialog showing wiki lint issues.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from dental_ai.core.i18n import tr
from dental_ai.core.wiki_lint import lint_wiki


class WikiLintDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("wiki.lint_title"))
        self.setMinimumSize(720, 420)
        lay = QVBoxLayout(self)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([
            tr("wiki.lint_severity"),
            tr("wiki.lint_rule"),
            tr("wiki.lint_path"),
            tr("wiki.lint_message"),
            tr("wiki.lint_suggestion"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.table.horizontalHeader().setSectionResizeMode(
            4, QHeaderView.ResizeMode.Stretch
        )
        lay.addWidget(self.table)

        issues = lint_wiki()
        self.table.setRowCount(len(issues))
        for row, issue in enumerate(issues):
            self.table.setItem(row, 0, QTableWidgetItem(issue.severity))
            self.table.setItem(row, 1, QTableWidgetItem(issue.rule))
            self.table.setItem(row, 2, QTableWidgetItem(issue.path))
            self.table.setItem(row, 3, QTableWidgetItem(issue.message))
            self.table.setItem(row, 4, QTableWidgetItem(issue.suggestion))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        lay.addWidget(buttons)
