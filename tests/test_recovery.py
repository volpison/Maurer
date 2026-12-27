# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import tempfile
import unittest
from pathlib import Path

from maurer.core import walls
from maurer.core.history import History
from maurer.core.model import Project
from maurer.storage import recovery
from maurer.storage.project_file import ProjectFileError


class RecoveryTests(unittest.TestCase):
    def test_round_trip(self):
        project = Project()
        walls.add_wall(project, (0, 0), (4, 0), 0.15, 2.8)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new" / "a.recovery"
            for original in (None, "house.maurer"):
                recovery.write(path, project, original)
                self.assertEqual(recovery.read(path), (project, original))
            self.assertEqual([p.name for p in path.parent.iterdir()], ["a.recovery"])

    def test_damaged_copies_are_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.recovery"
            for text in ("", "[]", '{"file_type": "maurer-project"}'):
                path.write_text(text, encoding="utf-8")
                with self.subTest(text), self.assertRaises(ProjectFileError):
                    recovery.read(path)

    def test_restored_work_counts_as_unsaved(self):
        history = History(Project())
        history.mark_unsaved()
        self.assertTrue(history.unsaved)
