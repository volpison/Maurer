# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

import numpy as np

from maurer.core import openings, walls
from maurer.core.model import Project
from maurer.geom.solids import project_mesh


class OpeningTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        self.wall = walls.add_wall(self.project, (0, 0), (4, 0), 0.15, 2.8)
        self.assertIsNone(self.add("door", 0.45))
        self.assertIsNone(self.add("window", 2.5))

    def add(self, kind, offset):
        return openings.add(self.project, openings.draft(self.project, self.wall.id, kind, offset))

    def test_places_that_do_not_fit(self):
        self.assertIn("overlap", self.add("door", 1.0))
        self.assertIn("wide", self.add("door", 3.9))
        self.assertEqual(len(self.project.openings), 2)
        self.assertIsNotNone(openings.wall_change_problem(self.project, self.wall.id, height=2.0))

    def test_click_is_kept_inside_the_wall(self):
        self.assertAlmostEqual(openings.offset_at(self.wall, (3.99, 0.1), 0.9), 3.55)

    def test_quantities_match_the_solid(self):
        total = walls.totals(self.project.walls.values(), self.project.openings.values())
        self.assertAlmostEqual(total.face_area, 4 * 2.8 - 0.9 * 2.1 - 1.2 * 1.2)
        self.assertEqual((total.doors, total.windows), (1, 1))
        mesh = project_mesh(self.project).astype(float)
        a, b, c = mesh[0::3, :3], mesh[1::3, :3], mesh[2::3, :3]
        self.assertAlmostEqual(float(np.sum(a * np.cross(b, c)) / 6), total.volume, places=5)

    def test_removing_a_wall_removes_its_openings(self):
        walls.remove_wall(self.project, self.wall.id)
        self.assertEqual(self.project.openings, {})

    def test_a_wall_keeps_some_thickness_and_height(self):
        project = Project()
        wall = walls.add_wall(project, (0, 0), (4, 0), 0.15, 2.8)
        for change in ({"thickness": 0.0}, {"height": 0.0}):
            self.assertIsNotNone(openings.wall_change_problem(project, wall.id, **change))
