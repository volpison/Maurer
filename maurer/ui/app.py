# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication

from maurer.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Maurer")
    data = QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    window = MainWindow(Path(data) / "recovery" if data else None)
    window.show()
    window.offer_recovery()
    return app.exec()
