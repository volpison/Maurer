# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Undo and redo by keeping whole copies of the (small) project."""

from maurer.core.model import Project


class History:
    def __init__(self, project: Project):
        self.project = project
        self._undo: list[Project] = []
        self._redo: list[Project] = []
        self._saved = project.copy()

    def remember(self) -> None:
        """Call just before a change."""
        self._undo.append(self.project.copy())
        self._redo.clear()

    def undo(self) -> None:
        if self._undo:
            self._redo.append(self.project)
            self.project = self._undo.pop()

    def redo(self) -> None:
        if self._redo:
            self._undo.append(self.project)
            self.project = self._redo.pop()

    def mark_saved(self) -> None:
        self._saved = self.project.copy()

    def mark_unsaved(self) -> None:
        """For work that exists in no file of the user's, such as a restored copy."""
        self._saved = None

    @property
    def unsaved(self) -> bool:
        return self.project != self._saved
