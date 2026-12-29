# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import json
import unittest
from dataclasses import replace

from maurer.core import openings
from maurer.core.model import Project, Slab, Wall
from maurer.storage import element_text, project_file

WALL, WINDOW, SLAB = 2, 30, 40


def house() -> Project:
    project = Project(walls={WALL: Wall(WALL, 1, (0, 0), (4, 0), 0.2, 2.8, {"note": "new"})},
                      next_id=WINDOW)
    assert openings.add(project, openings.draft(project, WALL, "window", 2.0)) is None
    project.slabs[SLAB] = Slab(SLAB, 1, ((0, 0), (4, 0), (4, 3)), 0.15)
    project.next_id = 41
    return project


class ElementTextTests(unittest.TestCase):
    def changed(self, element_id, **values) -> str:
        item = json.loads(element_text.text(house(), element_id))
        return json.dumps(item | values)

    def refused(self, element_id, written, words):
        project = house()
        with self.assertRaises(element_text.TextError) as caught:
            element_text.apply(project, element_id, written)
        self.assertIn(words, str(caught.exception))
        self.assertEqual(project, house())

    def test_untouched_text_changes_nothing(self):
        for element_id in (WALL, WINDOW, SLAB):
            project = house()
            written = element_text.text(project, element_id)
            self.assertEqual(element_text.apply(project, element_id, written), project)

    def test_a_change_is_applied_and_unknown_names_are_kept(self):
        project = house()
        found = element_text.apply(project, WALL, self.changed(WALL, end=[5.125, 0], tag=[1]))
        self.assertEqual(found.walls[WALL].end, (5.125, 0.0))
        self.assertEqual(found.walls[WALL].extra, {"note": "new", "tag": [1]})
        self.assertEqual(project, house())  # the original is left alone
        self.assertEqual(project_file.from_dict(project_file.to_dict(found)), found)

    def test_a_door_in_place_of_a_window_and_a_thicker_slab(self):
        door = self.changed(WINDOW, kind="door", sill=0, height=2.1)
        self.assertEqual(element_text.apply(house(), WINDOW, door).openings[WINDOW].kind, "door")
        slab = self.changed(SLAB, thickness=0.3)
        self.assertEqual(element_text.apply(house(), SLAB, slab).slabs[SLAB].thickness, 0.3)

    def test_mistakes_are_refused_with_a_reason(self):
        self.refused(WALL, '{\n  "id": 2,,\n}', "Line 2, column")
        self.refused(WALL, "[]", "braces")
        self.refused(WALL, '{"id": 2, "id": 2}', "twice")
        self.refused(WALL, self.changed(WALL, id=3), "cannot be changed")
        self.refused(WALL, self.changed(WALL, level_id=9), "no level")
        self.refused(WALL, self.changed(WALL, height="3"), "without quotes")
        self.refused(WALL, self.changed(WALL, height=float("nan")), "not a number")
        self.refused(WALL, self.changed(WALL, height=1e300), "too large")
        self.refused(WALL, self.changed(WALL, end=[0, 0]), "too short")
        self.refused(WALL, self.changed(WALL, end=[1, 0]), "no longer fit")
        self.refused(WINDOW, self.changed(WINDOW, width=9), "too wide")
        self.refused(WINDOW, self.changed(WINDOW, wall_id=99), "no wall")
        self.refused(WINDOW, self.changed(WINDOW, kind="hatch"), "door")
        self.refused(SLAB, self.changed(SLAB, outline=[[0, 0], [1, 1], [1, 0], [0, 1]]), "cross")
        misspelt = self.changed(WALL).replace("thickness", "thicknes")
        self.refused(WALL, misspelt, '"thickness" is missing')

    def test_values_of_the_wrong_sort_or_size_are_refused_not_crashed_on(self):
        self.refused(WINDOW, self.changed(WINDOW, kind=[]), "door")
        self.refused(WINDOW, self.changed(WINDOW, kind={}), "door")
        self.refused(WALL, self.changed(WALL, height=10**400), "too large")
        self.refused(WALL, self.changed(WALL, end=[10**400, 0]), "too large")

    def test_values_already_in_the_file_do_not_block_other_changes(self):
        # Opening a file accepts these, so the editor must not stop at them.
        for start, end in (((0, 0), (0.04, 0)), ((2e6, 0), (2e6 + 4, 0))):
            project = Project(walls={WALL: Wall(WALL, 1, start, end, 0.2, 2.8)}, next_id=3)
            item = json.loads(element_text.text(project, WALL))
            found = element_text.apply(project, WALL, json.dumps(item | {"height": 3.0}))
            self.assertEqual(found.walls[WALL].height, 3.0)
            with self.assertRaises(element_text.TextError):  # but new ones are still checked
                element_text.apply(project, WALL, json.dumps(item | {"end": [3e6, 0]}))

    def test_one_coordinate_of_a_far_point_can_change_alone(self):
        project = Project(walls={WALL: Wall(WALL, 1, (2e6, 0), (2e6 + 4, 0), 0.2, 2.8)}, next_id=3)
        item = json.loads(element_text.text(project, WALL))
        found = element_text.apply(project, WALL, json.dumps(item | {"start": [2e6, 1]}))
        self.assertEqual(found.walls[WALL].start, (2e6, 1.0))
        for start in ([3e6, 0], [2e6, 2e6]):
            with self.assertRaises(element_text.TextError):
                element_text.apply(project, WALL, json.dumps(item | {"start": start}))

    def test_values_nested_too_deeply_to_save_and_reopen_are_refused(self):
        written = self.changed(WALL, tag=0)
        for depth in (40, 990, 100_000):
            nested = "[" * depth + "]" * depth
            self.refused(WALL, written.replace('"tag": 0', f'"tag": {nested}'), "nested")

    def test_an_opening_can_move_to_another_wall_only_where_it_fits(self):
        project = house()
        project.walls[3] = replace(project.walls[WALL], id=3, start=(0, 5), end=(1, 5))
        with self.assertRaises(element_text.TextError):
            element_text.apply(project, WINDOW, self.changed(WINDOW, wall_id=3))
        moved = element_text.apply(project, WINDOW,
                                   self.changed(WINDOW, wall_id=3, offset=0.5, width=0.8))
        self.assertEqual(moved.openings[WINDOW].wall_id, 3)


if __name__ == "__main__":
    unittest.main()
