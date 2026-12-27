# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Kills a real Maurer with unsaved work, then restores it in a second one.

    python smoke_test_autosave.py
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication, QMessageBox

from maurer.storage import recovery
from maurer.storage.project_file import ProjectFileError
from maurer.ui import autosave
from maurer.ui.main_window import MainWindow

app = QApplication(sys.argv[:1])

if len(sys.argv) > 1:  # the Maurer that dies
    window = MainWindow(sys.argv[1])
    window.draw_wall((0, 0), (4, 0))
    window.autosave.flush()
    os._exit(0)  # no closing, no clean-up



def restore(folder):
    """A new window that answers Restore, and what it was asked about."""
    window = MainWindow(folder)
    asked = []
    window._ask_recovery = lambda original, newer: asked.append(newer) or QMessageBox.Yes
    window.offer_recovery()
    return window, asked


def die_with_work(folder):
    subprocess.run([sys.executable, __file__, str(folder)], check=True)


def ends(window):
    return [w.end for w in window.history.project.walls.values()]


with tempfile.TemporaryDirectory() as folder:
    living = MainWindow(folder)
    living.draw_wall((0, 0), (1, 0))
    assert living.autosave._timer.isActive(), "a change did not schedule a copy"
    living.autosave.flush()
    die_with_work(folder)
    living.draw_wall((2, 0), (3, 0))  # the running window's copy is now the newest
    living.autosave.flush()

    window, asked = restore(folder)
    assert asked == [False] and ends(window) == [(4, 0)], "the dead window's work was not restored"
    assert window.history.unsaved and window.path is None, "restored work should be unsaved"
    assert living.autosave.path.exists(), "a running window's copy was touched"
    before = window.autosave.path.stat().st_mtime_ns
    window.autosave.flush()
    assert window.autosave.path.stat().st_mtime_ns == before, "unchanged work was rewritten"

    target = Path(folder) / "house.maurer"
    assert window._write(str(target)), "could not save"
    living.autosave.discard()
    left = sorted(p.name for p in Path(folder).iterdir())
    assert left == ["house.maurer"], f"recovery copies left after saving: {left}"

with tempfile.TemporaryDirectory() as folder:
    # The file is saved again after the copy was made.
    die_with_work(folder)
    copy = next(Path(folder).glob("*.recovery"))
    target = Path(folder) / "house.maurer"
    target.write_text("newer", encoding="utf-8")
    data = json.loads(copy.read_text(encoding="utf-8"))
    data["original"] = str(target)
    copy.write_text(json.dumps(data), encoding="utf-8")
    os.utime(copy, (1, 1))
    window, asked = restore(folder)
    assert asked == [True] and window.path is None, "Save would aim at the newer file"

with tempfile.TemporaryDirectory() as folder:
    # A failed write is tried again; a copy that cannot be removed stops nothing.
    window = MainWindow(folder)
    messages = []
    window.autosave.failed.connect(messages.append)
    window.draw_wall((0, 0), (1, 0))
    with mock.patch.object(recovery, "write", side_effect=ProjectFileError("no")):
        window.autosave._timer.stop()
        window.autosave.flush()
    assert window.autosave._timer.isActive(), "no retry after a failed write"
    window.autosave.flush()
    with mock.patch.object(Path, "unlink", side_effect=PermissionError):
        window.autosave.discard()
    assert window.autosave.path is None and len(messages) == 2, messages

with tempfile.TemporaryDirectory() as folder:
    # A copy that disappears while being looked at is passed over.
    die_with_work(folder)
    real = autosave._lock

    def vanishing(path):
        path.unlink()
        return real(path)

    with mock.patch.object(autosave, "_lock", vanishing):
        assert list(MainWindow(folder).autosave.left_behind()) == []

with tempfile.TemporaryDirectory() as folder:
    # Work from a newer Maurer stays where it is.
    die_with_work(folder)
    copy = next(Path(folder).glob("*.recovery"))
    data = json.loads(copy.read_text(encoding="utf-8"))
    data["project"]["min_reader_version"] = 99
    copy.write_text(json.dumps(data), encoding="utf-8")
    with mock.patch.object(QMessageBox, "warning") as warning:
        MainWindow(folder).offer_recovery()
    assert warning.called and copy.exists(), "a newer copy was set aside"
print("autosave smoke test passed")
