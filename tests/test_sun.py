# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest
from datetime import datetime

import numpy as np

from maurer.core import sun
from maurer.core.model import Level, Project, Site, Slab, Wall
from maurer.geom.shadow import ground_mesh, light_matrix
from maurer.geom.solids import project_mesh

# Latitude, longitude, UTC offset, local time, azimuth, height: from pvlib's NREL SPA algorithm.
REFERENCE = (
    (-22.5, -50.0, -3, "2026-06-21T12:00", 6.944, 43.755),
    (-22.5, -50.0, -3, "2026-12-21T12:00", 103.538, 85.724),
    (-22.5, -50.0, -3, "2026-03-20T07:30", 83.953, 14.444),
    (51.5, 0.0, 0, "2026-06-21T05:00", 63.614, 9.161),
    (64.1, -21.9, 0, "2026-09-23T17:45", 248.314, 9.857),
    (35.7, 139.7, 9, "2031-11-02T15:20", 238.948, 14.994),
    (1.3, 103.8, 8, "2026-01-15T09:00", 113.918, 24.060),
    (-33.9, 151.2, 10, "2028-02-29T19:00", 256.233, -6.409),
)


class SunTests(unittest.TestCase):
    def test_against_a_reference_algorithm(self):
        for latitude, longitude, offset, when, azimuth, height in REFERENCE:
            with self.subTest(when=when, latitude=latitude):
                found = sun.position(Site(latitude, longitude, offset, 0),
                                     datetime.fromisoformat(when))
                self.assertAlmostEqual((found[0] - azimuth + 180) % 360 - 180, 0, delta=0.1)
                self.assertAlmostEqual(found[1], height, delta=0.05)

    def test_direction_follows_the_north_of_the_plan(self):
        for azimuth, north, expected in ((0, 0, (0, 1)), (90, 0, (1, 0)), (0, 90, (1, 0)),
                                         (270, 90, (0, 1))):
            x, y, z = sun.direction(azimuth, 0, north)
            np.testing.assert_allclose((x, y, z), (*expected, 0), atol=1e-12)

    def test_compass(self):
        self.assertEqual([sun.compass(a) for a in (0, 44, 180, 338)],
                         ["north", "northeast", "south", "north"])


class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.project = Project(levels={1: Level(1, "Ground floor", 2.0)},
                               walls={2: Wall(2, 1, (0, 0), (4, 0), 0.2, 3)})
        self.mesh = project_mesh(self.project)

    def test_ground_lies_under_the_walls(self):
        ground = ground_mesh(self.project, self.mesh)
        np.testing.assert_allclose(ground[:, 2], 1.995)
        self.assertLess(ground[:, 0].min(), -9)
        self.assertEqual(len(ground_mesh(Project(), np.empty((0, 6)))), 6)

    def test_ground_lies_under_slabs_too(self):
        levels = {1: Level(1, "Basement", -3.0)}
        only_slab = Project(levels=levels, slabs={2: Slab(2, 1, ((0, 0), (1, 0), (1, 1)), 0.15)})
        np.testing.assert_allclose(ground_mesh(only_slab, np.empty((0, 6)))[:, 2], -3.005,
                                   rtol=0, atol=1e-6)

    def test_the_sun_camera_holds_everything_and_nearer_means_sunward(self):
        points = np.vstack([self.mesh, ground_mesh(self.project, self.mesh)])
        for direction in ((0, 0, 1), (0.6, 0, 0.8), (0, -1, 0.001)):
            matrix, width = light_matrix(direction, points)
            seen = np.c_[points[:, :3], np.ones(len(points))] @ matrix.T
            self.assertLessEqual(np.abs(seen[:, :3]).max(), 1.0)
            self.assertGreater(width, 0)
            towards = matrix[:3, :3] @ np.array(direction, float)
            self.assertLess(towards[2], 0)


if __name__ == "__main__":
    unittest.main()
