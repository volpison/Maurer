# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

import numpy as np

from maurer.core import openings, walls
from maurer.core.model import Project
from maurer.geom.joints import outlines
from maurer.geom.solids import _prism, project_mesh


def build(*lines, thickness=0.2):
    project = Project()
    for start, end in lines:
        walls.add_wall(project, start, end, thickness, 3.0)
    return project


def covering(project, points):
    """How many wall outlines hold each point (even-odd rule)."""
    count = np.zeros(len(points), int)
    for polygon in outlines(project).values():
        inside = np.zeros(len(points), bool)
        for a, b in zip(polygon, np.roll(polygon, -1, axis=0), strict=True):
            if a[1] == b[1]:
                continue
            crosses = (a[1] > points[:, 1]) != (b[1] > points[:, 1])
            x = a[0] + (points[:, 1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            inside ^= crosses & (points[:, 0] < x)
        count += inside
    return count


def volume(project):
    mesh = project_mesh(project).astype(float)
    a, b, c = mesh[0::3, :3], mesh[1::3, :3], mesh[2::3, :3]
    return float(np.sum(a * np.cross(b, c)) / 6)


CASES = {
    "corner": [((0, 0), (2, 0)), ((0, 0), (0, 2))],
    "sharp corner": [((0, 0), (2, 0)), ((0, 0), (2, 1.5))],
    "three walls": [((0, 0), (2, 0)), ((0, 0), (0, 2)), ((0, 0), (-2, 0))],
    "uneven three": [((0, 0), (2, 0)), ((0, 0), (1.5, 1.5)), ((0, 0), (-1, 2))],
    "cross": [((0, 0), (2, 0)), ((0, 0), (0, 2)), ((0, 0), (-2, 0)), ((0, 0), (0, -2))],
    "against a wall": [((-2, 0), (2, 0)), ((0, 2), (0, 0))],
    "two against a wall": [((-2, 0), (2, 0)), ((-1, 1), (0, 0)), ((1, 1), (0, 0))],
    "both sides of a wall": [((-2, 0), (2, 0)), ((0, 1), (0, 0)), ((0, -1), (0, 0))],
}


class JointTests(unittest.TestCase):
    def test_walls_never_overlap_where_they_meet(self):
        points = np.random.default_rng(1).uniform(-0.5, 0.5, (4000, 2))
        for name, lines in CASES.items():
            with self.subTest(name):
                self.assertEqual(covering(build(*lines), points).max(), 1)

    def test_outer_corner_is_filled(self):
        project = build(*CASES["corner"])
        self.assertEqual(covering(project, np.array([[-0.08, -0.05]]))[0], 1)

    def test_room_solid_matches_the_quantities(self):
        project = build(((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0)))
        total = walls.totals(project.walls.values())
        self.assertAlmostEqual(volume(project), total.volume, places=5)

    def test_door_at_the_very_end_of_a_mitred_wall(self):
        project = build(*CASES["corner"])
        whole = volume(project)
        first = next(iter(project.walls))
        self.assertIsNone(openings.add(project, openings.draft(project, first, "door", 0.45)))
        # The mitre has already taken a 0.1 by 0.1 triangle out of the doorway.
        self.assertAlmostEqual(whole - volume(project), (0.9 * 0.2 - 0.005) * 2.1, places=5)

    def test_short_and_thick_walls_keep_a_proper_shape(self):
        cases = {
            "short corner": (0.6, [((0, 0), (0.25, 0)), ((0, 0), (0, 2))]),
            "swallowed by a wall": (0.6, [((-2, 0), (2, 0)), ((0, 0.25), (0, 0))]),
            "between two walls": (0.25, [((-1, 0), (1, 0)), ((-1, 0.25), (1, 0.25)),
                                         ((0, 0), (0, 0.25))]),
        }
        for name, (thickness, lines) in cases.items():
            with self.subTest(name):
                for polygon in outlines(build(*lines, thickness=thickness)).values():
                    x, y = polygon.T
                    area = np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))
                    self.assertGreater(area, 0.01)

    def test_door_from_the_very_start_leaves_no_loose_face(self):
        project = build(((0, 0), (2, 0)))
        wall = next(iter(project.walls))
        openings.add(project, openings.draft(project, wall, "door", 0.45))
        mesh = project_mesh(project)
        at_start = np.isclose(mesh[:, 0], 0) & np.isclose(np.abs(mesh[:, 3]), 1)
        # Only the lintel above the door has a face at the start of the wall.
        self.assertGreaterEqual(mesh[at_start, 2].min(), 2.1 - 1e-6)

    def test_caps_cover_an_outline_that_touches_itself(self):
        outline = np.array([(2, -0.3), (2.1, -0.3), (2, 0), (2.1, 0.3), (2, 0.3)])
        mesh = _prism(outline, 0.0, 1.0)
        top = mesh[mesh[:, 5] == 1]
        a, b, c = top[0::3, :2], top[1::3, :2], top[2::3, :2]
        u, v = b - a, c - a
        areas = (u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / 2
        self.assertTrue(np.all(areas > 0))
        self.assertAlmostEqual(float(areas.sum()), 0.03)
