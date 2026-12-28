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
import time
from pathlib import Path
from unittest import mock

from PySide6.QtWidgets import QApplication, QMessageBox

from maurer.core.model import Project, Site
from maurer.geom import sunlight
from maurer.storage import project_file, recovery
from maurer.storage.project_file import ProjectFileError
from maurer.ui import autosave, main_window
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
    living.autosave._timer.start(50)  # let the timer itself write it, only sooner
    deadline = time.monotonic() + 5
    while living.autosave.path is None and time.monotonic() < deadline:
        app.processEvents()
    assert living.autosave.path and living.autosave.path.exists(), "the timer wrote nothing"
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
    saved = json.loads(window.autosave.path.read_text(encoding="utf-8"))
    assert saved["original"] is None, "a second crash would aim Save at the file again"
    window.autosave.discard()

with tempfile.TemporaryDirectory() as folder:
    # The file is saved again while the question is open; one that cannot be checked counts too.
    die_with_work(folder)
    copy = next(Path(folder).glob("*.recovery"))
    target = Path(folder) / "house.maurer"
    target.write_text("old", encoding="utf-8")
    os.utime(target, (1, 1))
    data = json.loads(copy.read_text(encoding="utf-8"))
    data["original"] = str(target)
    copy.write_text(json.dumps(data), encoding="utf-8")
    window = MainWindow(folder)

    def save_elsewhere(original, newer):
        assert not newer
        target.write_text("newer", encoding="utf-8")
        os.utime(target, (copy.stat().st_mtime + 10,) * 2)
        return QMessageBox.Yes

    window._ask_recovery = save_elsewhere
    window.offer_recovery()
    assert window.path is None and ends(window) == [(4, 0)], "Save would aim at the newer file"
    with mock.patch.object(Path, "stat", side_effect=PermissionError):
        assert main_window._saved_since(str(target), copy)
    assert not main_window._saved_since(str(target) + ".gone", copy)
    os.utime(target, (copy.stat().st_mtime - 1,) * 2)
    assert main_window._saved_since(str(target), copy), "too close to tell apart on FAT"
    window.autosave.discard()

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
# A copy from 0.4 has no mark: the one worked out on restore is written into it at once.
with tempfile.TemporaryDirectory() as folder:
    original = Path(folder) / "old.maurer"
    project_file.save(Project(), original)
    copies = Path(folder) / "copies"
    copies.mkdir()
    old_copy = copies / "old.recovery"
    recovery.write(old_copy, Project(), str(original))  # without a mark
    later = time.time() + 10
    os.utime(old_copy, (later, later))
    window, _asked = restore(copies)
    assert recovery.original_mark(old_copy) == project_file.mark(original), "mark not kept"
    window.autosave.discard()

# A long calculation starts only after unsaved work has its copy.
with tempfile.TemporaryDirectory() as folder:
    window = MainWindow(folder)
    window.draw_wall((0, 0), (4, 0))
    window.history.project.site = Site(-10.5, -40.25, -3, 0)
    assert window.autosave.path is None, "the copy was written before it was due"
    copied = []

    def look(*_args):
        copied.append(window.autosave.path is not None and window.autosave.path.exists())

    with (mock.patch.object(sunlight, "study", side_effect=lambda *a: look() or []),
          mock.patch.object(main_window.SunlightDialog, "exec")):
        window.sunlight_report()
    assert copied == [True], "no recovery copy before the study"
    window.autosave.discard()

print("autosave smoke test passed")
