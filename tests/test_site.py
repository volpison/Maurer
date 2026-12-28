# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

from maurer.core.model import Project, Site
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError

HOUSE = Site(-10.5, -40.25, -3.0, 30.0)


class SiteTests(unittest.TestCase):
    def test_saved_and_opened_again(self):
        project = Project(site=HOUSE)
        data = project_file.to_dict(project)
        self.assertEqual((data["schema_version"], data["min_reader_version"]), (6, 1))
        self.assertEqual(project_file.from_dict(data), project)
        self.assertEqual(project.copy(), project)

    def test_older_files_have_no_location(self):
        data = project_file.to_dict(Project())
        data["schema_version"] = 5
        del data["building"]["site"]
        self.assertIsNone(project_file.from_dict(data).site)

    def test_unknown_fields_are_kept(self):
        data = project_file.to_dict(Project(site=HOUSE))
        data["building"]["site"]["altitude"] = 500
        again = project_file.to_dict(project_file.from_dict(data))
        self.assertEqual(again["building"]["site"]["altitude"], 500)

    def test_damaged_locations_are_refused_with_a_message(self):
        good = project_file.to_dict(Project(site=HOUSE))["building"]["site"]
        for bad in (5, {}, {**good, "latitude": 91}, {**good, "utc_offset": "noon"},
                    {**good, "north": -1}, {**good, "longitude": float("nan")}):
            data = project_file.to_dict(Project())
            data["building"]["site"] = bad
            with self.subTest(bad), self.assertRaises(ProjectFileError):
                project_file.from_dict(data)


if __name__ == "__main__":
    unittest.main()
