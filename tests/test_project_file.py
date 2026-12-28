# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from maurer.core import openings, walls
from maurer.core.model import Project
from maurer.storage import project_file, recovery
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
        newer = project_file.to_dict(self.project) | {"min_reader_version": 6}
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

    def test_impossible_files_are_refused_with_a_message(self):
        openings.add(self.project, openings.draft(self.project, 2, "door", 1.0))
        cases = {
            "shared ID": lambda d: d["building"]["openings"][0].update(id=2),
            "repeated wall": lambda d: d["building"]["walls"].append(d["building"]["walls"][0]),
            "no levels": lambda d: d["building"].update(levels=[], walls=[], openings=[]),
            "infinite version": lambda d: d.update(min_reader_version=float("inf")),
            "huge number": lambda d: d["building"]["walls"][0].update(height=10 ** 400),
        }
        for name, damage in cases.items():
            data = project_file.to_dict(self.project)
            damage(data)
            with self.subTest(name), self.assertRaises(ProjectFileError):
                project_file.from_dict(data)

    def test_newer_reader_floor_is_kept(self):
        data = project_file.to_dict(self.project) | {"schema_version": 7, "min_reader_version": 2}
        self.assertEqual(project_file.to_dict(project_file.from_dict(data)), data)

    def test_failed_save_leaves_no_partial_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            path.write_bytes(b'{"schema_version": 1}')
            failure = mock.patch("os.replace", side_effect=OSError("disk full"))
            with failure, self.assertRaises(ProjectFileError):
                project_file.save(self.project, path)
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["house.maurer"])

    def test_failed_save_keeps_the_last_good_backup(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            backup = path.with_name("house.maurer.bak")
            project_file.save(self.project, path)
            walls.add_wall(self.project, (4, 0), (4, 3), 0.15, 2.8)
            project_file.save(self.project, path)
            before = (path.read_bytes(), backup.read_bytes())
            real = os.replace

            def locked(source, target):
                if Path(target) == path:
                    raise OSError("locked")
                real(source, target)

            with mock.patch("os.replace", locked), self.assertRaises(ProjectFileError):
                project_file.save(self.project, path)
            self.assertEqual((path.read_bytes(), backup.read_bytes()), before)
            self.assertEqual(len(list(Path(folder).iterdir())), 2)

    @unittest.skipIf(os.name == "nt", "Windows has no permission bits")
    def test_private_files_stay_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            project_file.save(self.project, path)
            path.chmod(0o600)
            project_file.save(self.project, path)
            for file in Path(folder).iterdir():
                self.assertEqual(file.stat().st_mode & 0o777, 0o600, file.name)

    def test_long_file_names_can_be_saved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ("h" * 220 + ".maurer")
            project_file.save(self.project, path)
            project_file.save(self.project, path)
            self.assertEqual(project_file.load(path), self.project)


class MarkTests(unittest.TestCase):
    def test_a_mark_changes_only_with_the_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "house.maurer"
            self.assertIsNone(project_file.mark(path))
            written = project_file.save(Project(), path)
            self.assertEqual(project_file.mark(path), written)
            self.assertEqual(project_file.load_marked(path)[1], written)
            path.write_bytes(path.read_bytes() + b"\\n")
            self.assertNotEqual(project_file.mark(path), written)

    def test_a_recovery_copy_remembers_the_mark_of_its_original(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "a.recovery"
            recovery.write(copy, Project(), "house.maurer", "abc")
            self.assertEqual(recovery.original_mark(copy), "abc")
            copy.write_text("{}", encoding="utf-8")
            self.assertIsNone(recovery.original_mark(copy))
