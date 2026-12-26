# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

import numpy as np

from maurer.core.model import Project, Wall
from maurer.geom.camera import framing_distance, view_projection
from maurer.geom.solids import project_mesh, wall_mesh


class MeshTests(unittest.TestCase):
    def test_wall_solid_has_right_volume_and_outward_faces(self):
        mesh = wall_mesh(Wall(2, 1, (0, 0), (3, 4), 0.2, 3.0), 0.0)
        self.assertEqual(mesh.shape, (36, 6))
        a, b, c = mesh[0::3, :3], mesh[1::3, :3], mesh[2::3, :3]
        # Signed volume is positive only when every triangle faces outwards.
        self.assertAlmostEqual(float(np.sum(a * np.cross(b, c)) / 6), 5 * 0.2 * 3.0)

    def test_empty_project(self):
        self.assertEqual(project_mesh(Project()).shape, (0, 6))


class CameraTests(unittest.TestCase):
    def test_target_is_at_screen_centre(self):
        matrix = view_projection((2, 3, 1), 0.7, 0.5, 10, 1.5)
        clip = matrix @ np.array([2, 3, 1, 1])
        np.testing.assert_allclose(clip[:2] / clip[3], [0, 0], atol=1e-9)

    def test_framing_fits_a_narrow_view(self):
        for aspect in (0.5, 1.0, 2.0):
            distance = framing_distance(5.0, aspect)
            matrix = view_projection((0, 0, 0), 0.0, 0.5, distance, aspect)
            for point in np.vstack([np.eye(3), -np.eye(3)]) * 5.0:
                clip = matrix @ np.append(point, 1)
                self.assertTrue(np.all(np.abs(clip[:2] / clip[3]) <= 1), (aspect, point))
