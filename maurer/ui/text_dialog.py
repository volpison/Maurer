# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Edit one element as text. The window stays open until the text can be applied."""

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout

from maurer.storage import element_text

NOTE = ('Lengths are in metres. The "id" cannot be changed. Other names you add are kept in '
        "the project but not used.")


class TextDialog(QDialog):
    def __init__(self, title: str, written: str, apply, parent=None):
        """apply(text) returns the changed project or raises element_text.TextError."""
        super().__init__(parent)
        self.setWindowTitle(f"Edit as text - {title}")
        self.resize(520, 380)
        self.apply, self.result_project = apply, None

        self.text = QPlainTextEdit()
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.text.setPlainText(written)
        self.text.setTabChangesFocus(True)
        note, self.problem = QLabel(NOTE), QLabel()
        for label in (note, self.problem):
            label.setWordWrap(True)
        self.problem.setStyleSheet("color: #c0392b")
        buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Apply).clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(note)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.problem)
        layout.addWidget(buttons)
        self.text.setFocus()

    def accept(self):
        try:
            self.result_project = self.apply(self.text.toPlainText())
        except element_text.TextError as error:
            self.problem.setText(f"Not applied. {error}")
            return
        super().accept()
