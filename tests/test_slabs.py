# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from maurer.core import slabs
from maurer.core.model import Project
from maurer.geom.solids import project_mesh
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError

L_SHAPE = ((0, 0), (6, 0), (6, 2), (3, 2), (3, 4), (0, 4))


def volume(mesh):
    a, b, c = (mesh[i::3, :3] for i in range(3))
    return float((a * np.cross(b, c)).sum() / 6)


def version_3(**slab):
    data = project_file.to_dict(Project())
    data["schema_version"] = data["min_reader_version"] = 3
    data["building"]["slabs"] = [{"id": 2, "level_id": 1, "thickness": 0.15, **slab}]
    return data


class SlabTests(unittest.TestCase):
    def test_area_and_solid_agree_drawn_either_way(self):
        for outline in (L_SHAPE, L_SHAPE[::-1]):
            project = Project()
            slab = slabs.add(project, 1, outline, 0.2)
            self.assertAlmostEqual(slabs.area(slab), 18)
            self.assertAlmostEqual(volume(project_mesh(project)), 18 * 0.2, places=4)

    def test_outlines_that_cannot_be_slabs(self):
        for outline in (((0, 0), (1, 0)),
                        ((0, 0), (2, 2), (2, 0), (0, 2)),  # crosses
                        ((0, 0), (4, 0), (2, 0), (2, 2)),  # folds back
                        ((0, 0), (4, 0), (4, 2), (2, 0), (0, 2)),  # touches a side
                        ((0, 0), (1, 0), (2, 0)),  # no area
                        ((0, 0), (0.01, 0), (1, 1))):  # corners too close
            with self.subTest(outline):
                self.assertIsNotNone(slabs.problem(outline))
                self.assertIsNone(slabs.add(Project(), 1, outline))

    def test_a_corner_in_line_with_a_side_is_fine(self):
        self.assertIsNone(slabs.problem(((0, 0), (2, 0), (4, 0), (4, 3), (0, 3))))

    def test_version_3_rectangles_become_outlines(self):
        old = version_3(start=[4, 3], end=[0, 0], material="oak")
        slab = project_file.from_dict(old).slabs[2]
        self.assertEqual(slab.outline, ((4, 3), (0, 3), (0, 0), (4, 0)))
        self.assertEqual(slab.extra, {"material": "oak"})

    def test_rectangle_saved_by_0_3_into_a_version_4_file_still_opens(self):
        # 0.3 may edit a version 4 file without slabs, and writes its own kind of slab into it.
        data = version_3(start=[0, 0], end=[4, 3])
        data["schema_version"] = 4
        project = project_file.from_dict(data)
        self.assertEqual(project.slabs[2].outline, ((0, 0), (4, 0), (4, 3), (0, 3)))
        self.assertEqual(project.slabs[2].extra, {})

    def test_damaged_version_3_slabs_are_refused_with_a_message(self):
        for bad in ({}, {"start": [0], "end": [1, 1]}, {"start": 5, "end": [1, 1]}):
            with self.subTest(bad), self.assertRaises(ProjectFileError):
                project_file.from_dict(version_3(**bad))
        for entry in (5, None, []):
            data = version_3()
            data["building"]["slabs"] = [entry]
            with self.subTest(entry), self.assertRaises(ProjectFileError):
                project_file.from_dict(data)

    def test_outline_round_trip_and_backup_of_version_3(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            path.write_text(json.dumps(version_3(start=[0, 0], end=[4, 3])),
                            encoding="utf-8")
            original = path.read_bytes()
            project = project_file.load(path)
            slabs.add(project, 1, L_SHAPE)
            project_file.save(project, path)
            self.assertEqual(project_file.load(path), project)
            self.assertEqual(path.with_name("house.maurer.v3.bak").read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
