# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import tempfile
import unittest
from pathlib import Path

from maurer.core import openings, walls
from maurer.core.model import Project
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError


class ProjectFileTests(unittest.TestCase):
    def setUp(self):
        self.project = Project()
        walls.add_wall(self.project, (0, 0), (4, 0), 0.15, 2.8)

    def test_round_trip_and_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            project_file.save(self.project, path)
            project_file.save(self.project, path)
            self.assertEqual(project_file.load(path), self.project)
            self.assertTrue(path.with_name("house.maurer.bak").exists())

    def test_unknown_fields_survive(self):
        data = project_file.to_dict(self.project)
        data["author_note"] = "keep"
        data["building"]["roofs"] = [1]
        data["building"]["walls"][0]["material"] = "brick"
        data["schema_version"] = 7
        again = project_file.to_dict(project_file.from_dict(data))
        self.assertEqual(again, data)

    def test_refusals(self):
        newer = project_file.to_dict(self.project) | {"min_reader_version": 3}
        broken = project_file.to_dict(self.project)
        broken["building"]["walls"][0]["height"] = -1
        for bad in ([], {"file_type": "other"}, newer, broken):
            with self.subTest(bad=bad), self.assertRaises(ProjectFileError):
                project_file.from_dict(bad)

    def test_version_1_file_opens_and_is_kept_when_saved(self):
        sample = Path(__file__).parent / "data" / "v1-room.maurer"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "room.maurer"
            path.write_bytes(sample.read_bytes())
            project = project_file.load(path)
            self.assertEqual((len(project.walls), project.openings), (6, {}))
            project_file.save(project, path)
            project_file.save(project, path)
            kept = path.with_name("room.maurer.v1.bak")
            self.assertEqual(kept.read_bytes(), sample.read_bytes())

    def test_openings_round_trip_and_need_a_new_reader(self):
        openings.add(self.project, openings.draft(self.project, 2, "door", 1.0))
        data = project_file.to_dict(self.project)
        self.assertEqual(project_file.from_dict(data), self.project)
        self.assertEqual(data["min_reader_version"], 2)
