# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import json
import os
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
                with self.subTest(text), self.assertRaises(ProjectFileError) as caught:
                    recovery.read(path)
                self.assertNotIsInstance(caught.exception, recovery.KeepCopyError)

    def test_copies_that_may_work_later_are_told_apart(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.recovery"
            with self.assertRaises(recovery.KeepCopyError):
                recovery.read(folder)  # cannot be read at all
            recovery.write(path, Project(), None)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["project"]["min_reader_version"] = 99
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(recovery.KeepCopyError):
                recovery.read(path)

    def test_bad_contents_are_reported_as_a_damaged_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.recovery"
            recovery.write(path, Project(), None)
            good = json.loads(path.read_text(encoding="utf-8"))
            bad_parts = [{"original": "a\0b"}, {"project": {**good["project"], "building": 1}}]
            if os.name == "posix":  # Windows file names may hold a lone surrogate
                bad_parts.append({"original": "\ud800"})
            for bad in bad_parts:
                path.write_text(json.dumps({**good, **bad}), encoding="utf-8")
                with self.subTest(bad), self.assertRaisesRegex(
                        ProjectFileError, "recovery copy") as caught:
                    recovery.read(path)
                self.assertNotIsInstance(caught.exception, recovery.KeepCopyError)

    @unittest.skipUnless(os.name == "posix", "Windows has no permission bits to check")
    def test_copies_are_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new" / "a.recovery"
            recovery.write(path, Project(), None)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)

    def test_restored_work_counts_as_unsaved(self):
        history = History(Project())
        history.mark_unsaved()
        self.assertTrue(history.unsaved)
