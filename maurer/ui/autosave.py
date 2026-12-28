# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Keeps a recovery copy while there are unsaved changes.

Each window has its own copy and holds a lock on it. A copy whose lock is free
was left behind by a Maurer that did not close properly.
"""

import uuid
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal

from maurer.storage import recovery
from maurer.storage.project_file import ProjectFileError

DELAY = 5000  # milliseconds from a change to the copy


def _modified(path: Path) -> float | None:
    try:
        return path.stat().st_mtime
    except OSError:  # another Maurer removed it meanwhile
        return None


def _lock(path: Path) -> QLockFile | None:
    lock = QLockFile(str(path) + ".lock")
    lock.setStaleLockTime(0)  # only a lock of a process that is gone is stale
    return lock if lock.tryLock(0) else None


class Autosave(QObject):
    failed = Signal(str)  # a message for the user

    def __init__(self, folder):
        """Without a folder, nothing is ever written."""
        super().__init__()
        self.folder = None if folder is None else Path(folder)
        self.path = None  # this window's copy
        self._held = None
        self._pending = None  # (history, original file, its mark)
        self._written = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DELAY)
        self._timer.timeout.connect(self.flush)

    def changed(self, history, original: str | None, mark: str | None = None) -> None:
        """Call after every change; the copy follows a few seconds later."""
        if self.folder is None:
            return
        if not history.unsaved:
            self.discard()
            return
        self._pending = (history, original, mark)
        if not self._timer.isActive():
            self._timer.start()

    def flush(self) -> None:
        if self._pending is None:
            return
        history, original, mark = self._pending
        state = (history.project.copy(), original, mark)
        if state == self._written:
            return
        try:
            if self.path is None:
                self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                path = self.folder / (uuid.uuid4().hex + recovery.SUFFIX)
                self._held = _lock(path)
                if self._held is None:
                    raise ProjectFileError(
                        "The recovery copy could not be written. Save your project now.")
                self.path = path
            recovery.write(self.path, history.project, original, mark)
            self._written = state
        except (OSError, ProjectFileError):
            self.failed.emit("Autosave failed. Save your project now.")
            self._timer.start()  # try again, even if nothing else changes

    def discard(self) -> None:
        """The work was saved or thrown away on purpose."""
        self._timer.stop()
        self._pending = self._written = None
        if self.path is not None:
            path, lock = self.path, self._held
            self.path = self._held = None
            self.remove(path)
            lock.unlock()

    def remove(self, path: Path) -> None:
        """A copy that cannot be removed is reported, and never stops the user."""
        try:
            path.unlink(missing_ok=True)
        except OSError:
            self.failed.emit(
                "An old recovery copy could not be removed. Maurer may offer it again.")

    def left_behind(self):
        """(path, lock) of each copy that no running Maurer owns, newest first."""
        if self.folder is None or not self.folder.is_dir():
            return
        found = [(when, path) for path in self.folder.glob("*" + recovery.SUFFIX)
                 if (when := _modified(path)) is not None]
        for _, path in sorted(found, reverse=True):
            if path != self.path and (lock := _lock(path)) is not None:
                if path.exists():
                    yield path, lock
                else:
                    lock.unlock()

    def adopt(self, path: Path, lock: QLockFile, project, original: str | None) -> None:
        """Carry on with a restored copy, so it stays until the work is saved."""
        self.discard()
        self.path, self._held = path, lock
        # What the copy holds, which may lack a mark: it is rewritten only when that differs.
        self._written = (project.copy(), original, recovery.original_mark(path))
