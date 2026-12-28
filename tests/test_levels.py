# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np

from maurer.core import levels, slabs, walls
from maurer.core.model import Project
from maurer.geom.solids import project_mesh
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError


def volume(mesh):
    a, b, c = mesh[0::3, :3].astype(float), mesh[1::3, :3], mesh[2::3, :3]
    return float(np.sum(a * np.cross(b, c)) / 6)


class LevelTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        walls.add_wall(self.project, (0, 0), (4, 0), 0.15, 2.8)
        self.upper = levels.add(self.project)
        self.slab = slabs.add(self.project, self.upper.id,
                              slabs.rectangle((4, 3), (0, 0)))

    def test_new_level_sits_above_the_walls_and_a_slab(self):
        self.assertAlmostEqual(self.upper.elevation, 2.95)
        self.assertEqual(levels.below(self.project, self.upper.id).id, 1)

    def test_slab_quantities_match_the_solid(self):
        total = slabs.totals(self.project.slabs.values())
        self.assertAlmostEqual(total.area, 12)
        both = walls.totals(self.project.walls.values()).volume + total.volume
        self.assertAlmostEqual(volume(project_mesh(self.project)), both, places=5)

    def test_hiding_upper_levels(self):
        self.assertEqual(float(project_mesh(self.project, top=0.0)[:, 2].max()),
                         float(np.float32(2.8)))

    def test_only_empty_levels_go_and_one_stays(self):
        self.assertIn("not empty", levels.remove_problem(self.project, self.upper.id))
        self.assertIn("at least one", levels.remove_problem(Project(), 1))

    def test_snapping_is_limited_to_the_given_levels(self):
        self.assertEqual(walls.snap((4.2, 0.1), self.project, 0.5, levels={1}), (4, 0))
        self.assertEqual(walls.snap((4.2, 0.1), self.project, 0.5, levels=set()), (4.25, 0.0))

    def test_round_trip_needs_the_new_reader(self):
        data = project_file.to_dict(self.project)
        self.assertEqual((data["schema_version"], data["min_reader_version"]), (6, 4))
        self.assertEqual(project_file.from_dict(data), self.project)
        data["building"]["slabs"][0]["level_id"] = 99
        with self.assertRaises(ProjectFileError):
            project_file.from_dict(data)

    def test_version_2_file_opens_and_is_kept_when_saved(self):
        sample = Path(__file__).parent / "data" / "v2-room.maurer"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "room.maurer"
            path.write_bytes(sample.read_bytes())
            project = project_file.load(path)
            self.assertEqual((len(project.walls), len(project.openings), project.slabs),
                             (4, 1, {}))
            project_file.save(project, path)
            self.assertEqual(path.with_name("room.maurer.v2.bak").read_bytes(),
                             sample.read_bytes())
            self.assertNotIn(".tmp", " ".join(os.listdir(folder)))

    def test_the_nearest_of_wall_ends_and_extra_corners_wins(self):
        corners = [(-0.075, -0.075)]
        self.assertEqual(walls.snap((-0.1, -0.1), self.project, 0.3, corners=corners), corners[0])
        self.assertEqual(walls.snap((-0.01, 0.0), self.project, 0.3, corners=corners), (0, 0))
