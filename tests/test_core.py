# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

from maurer.core import walls
from maurer.core.history import History
from maurer.core.model import Level, Project


class WallTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.wall = walls.add_wall(self.project, (0, 0), (4, 0), 0.15, 2.8)

    def test_totals(self):
        total = walls.totals(self.project.walls.values())
        self.assertEqual(total.count, 1)
        self.assertAlmostEqual(total.face_area, 11.2)
        self.assertAlmostEqual(total.volume, 1.68)

    def test_new_wall_goes_on_an_existing_level(self):
        project = Project({7: Level(7, "Attic", 3.0)}, next_id=8)
        self.assertEqual(walls.add_wall(project, (0, 0), (1, 0), 0.15, 2.8).level_id, 7)

    def test_too_short_is_refused(self):
        self.assertIsNone(walls.add_wall(self.project, (0, 0), (0.01, 0), 0.15, 2.8))

    def test_snap_prefers_wall_end_then_grid(self):
        self.assertEqual(walls.snap((4.1, 0.05), self.project, 0.2), (4, 0))
        self.assertEqual(walls.snap((2.1, 1.9), self.project, 0.2), (2.0, 2.0))

    def test_undo_redo_and_unsaved(self):
        history = History(Project())
        history.remember()
        walls.add_wall(history.project, (0, 0), (1, 0), 0.15, 2.8)
        self.assertTrue(history.unsaved)
        history.undo()
        self.assertFalse(history.unsaved)
        history.redo()
        self.assertEqual(len(history.project.walls), 1)
