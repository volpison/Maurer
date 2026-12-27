# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Kills a real Maurer with unsaved work, then restores it in a second one.

    python smoke_test_autosave.py
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from maurer.ui.main_window import MainWindow

app = QApplication(sys.argv[:1])

if len(sys.argv) > 1:  # the Maurer that dies
    window = MainWindow(sys.argv[1])
    window.draw_wall((0, 0), (4, 0))
    window.autosave.flush()
    os._exit(0)  # no closing, no clean-up

with tempfile.TemporaryDirectory() as folder:
    living = MainWindow(folder)
    living.draw_wall((0, 0), (1, 0))
    living.autosave.flush()
    subprocess.run([sys.executable, __file__, folder], check=True)

    window = MainWindow(folder)
    window._ask_recovery = lambda copy, original: QMessageBox.Yes
    window.offer_recovery()
    restored = list(window.history.project.walls.values())
    assert [w.end for w in restored] == [(4, 0)], "the dead window's work was not restored"
    assert window.history.unsaved and window.path is None, "restored work should be unsaved"
    assert living.autosave.path.exists(), "a running window's copy was touched"

    target = Path(folder) / "house.maurer"
    assert window._write(str(target)), "could not save"
    living.autosave.discard()
    left = sorted(p.name for p in Path(folder).iterdir())
    assert left == ["house.maurer"], f"recovery copies left after saving: {left}"
print("autosave smoke test passed")
