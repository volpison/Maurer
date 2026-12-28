# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest

from maurer.core import levels, room_names, rooms, walls
from maurer.core.model import Project
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError


def house():
    project = Project()
    for line in (((0, 0), (4, 0)), ((4, 0), (4, 3)), ((4, 3), (0, 3)), ((0, 3), (0, 0))):
        walls.add_wall(project, *line, 0.2, 2.8)
    return project


def only_room(project):
    [room] = rooms.find(project.walls.values())
    return room


class RoomNameTests(unittest.TestCase):
    def test_give_rename_and_remove(self):
        project = house()
        room = only_room(project)
        for name in ("  Kitchen ", "Bedroom"):
            room_names.give(project, 1, room, (1, 1), name)
            self.assertEqual([n.name for n in room_names.inside(project, 1, room)], [name.strip()])
        room_names.give(project, 1, room, (1, 1), " ")
        self.assertEqual(project.room_names, {})

    def test_a_long_name_is_cut_without_a_trailing_space(self):
        self.assertEqual(room_names.clean("A" * 59 + " B"), "A" * 59)

    def test_names_follow_the_spot_when_rooms_split_and_merge(self):
        project = house()
        room_names.give(project, 1, only_room(project), (1, 1), "Kitchen")
        wall = walls.add_wall(project, (2, 0), (2, 3), 0.2, 2.8)
        left, right = sorted(rooms.find(project.walls.values()), key=lambda r: r.label)
        self.assertEqual(len(room_names.inside(project, 1, left)), 1)
        self.assertEqual(room_names.inside(project, 1, right), [])
        room_names.give(project, 1, right, (3, 1), "Hall")
        walls.remove_wall(project, wall.id)
        merged = only_room(project)
        self.assertEqual([n.name for n in room_names.inside(project, 1, merged)],
                         ["Kitchen", "Hall"])
        room_names.give(project, 1, merged, (3, 1), "Living room")
        self.assertEqual([n.name for n in project.room_names.values()], ["Living room"])

    def test_saved_and_opened_again(self):
        project = house()
        room_names.give(project, 1, only_room(project), (1, 1), "Cozinha")
        data = project_file.to_dict(project)
        self.assertEqual((data["schema_version"], data["min_reader_version"]), (6, 1))
        self.assertEqual(project_file.from_dict(data), project)

    def test_version_4_files_have_no_names(self):
        data = project_file.to_dict(house())
        data["schema_version"] = 4
        del data["building"]["room_names"]
        self.assertEqual(project_file.from_dict(data).room_names, {})

    def test_names_go_with_their_level(self):
        project = house()
        upper = levels.add(project)
        room_names.give(project, upper.id, only_room(project), (1, 1), "Attic")
        data = project_file.to_dict(project)
        levels.remove(project, upper.id)
        self.assertEqual(project.room_names, {})
        data["building"]["levels"].pop()  # as 0.4 would leave the file
        self.assertEqual(project_file.from_dict(data).room_names, {})

    def test_damaged_names_are_refused_with_a_message(self):
        for bad in (5, {}, {"id": 9, "level_id": 1, "at": [1], "name": "a"},
                    {"id": 2, "level_id": 1, "at": [1, 1], "name": "a"},
                    {"id": 9, "level_id": 1, "at": [1, 1], "name": " "}):
            data = project_file.to_dict(house())
            data["building"]["room_names"] = [bad]
            with self.subTest(bad), self.assertRaises(ProjectFileError):
                project_file.from_dict(data)


if __name__ == "__main__":
    unittest.main()
