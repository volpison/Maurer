# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest
from dataclasses import replace

from maurer.core import rooms, walls
from maurer.core.model import Project


def build(*lines, thickness=0.2):
    project = Project()
    for line in lines:
        start, end, *own = line
        walls.add_wall(project, start, end, own[0] if own else thickness, 2.8)
    return rooms.find(project.walls.values())


def loop(*corners):
    return [(a, b) for a, b in zip(corners, corners[1:] + corners[:1], strict=True)]


BOX = loop((0, 0), (4, 0), (4, 3), (0, 3))


class RoomTests(unittest.TestCase):
    def areas(self, found, expected):
        self.assertEqual(len(found), len(expected), found)
        for room, area in zip(sorted(found, key=lambda r: r.area), sorted(expected), strict=True):
            self.assertAlmostEqual(room.area, area, 6)

    def test_measured_to_the_wall_faces(self):
        found = build(*BOX)
        self.areas(found, [3.8 * 2.8])
        self.assertAlmostEqual(found[0].perimeter, 2 * (3.8 + 2.8))

    def test_walls_thicker_than_the_room_leave_no_room(self):
        square = loop((0, 0), (0.5, 0), (0.5, 0.5), (0, 0.5))
        for thickness in (0.6, 1.0):
            self.assertEqual(build(*square, thickness=thickness), [])
        self.areas(build(*square, thickness=0.1), [0.4 * 0.4])

    def test_label_box_must_be_all_floor(self):
        room = build(*loop((0, 0), (4, 0), (4, 0.4), (0, 0.4)))[0]  # 3.8 x 0.2 of floor
        self.assertTrue(rooms.fits(room, 1.0, 0.15))
        self.assertFalse(rooms.fits(room, 1.0, 0.3))
        self.assertFalse(rooms.fits(room, 4.0, 0.15))

    def test_label_box_must_not_cover_a_small_inner_enclosure(self):
        column = loop((5.8, 3.6), (6.2, 3.6), (6.2, 3.9), (5.8, 3.9))
        room = max(build(*loop((0, 0), (12, 0), (12, 6), (0, 6)), *column), key=lambda r: r.area)
        self.assertTrue(rooms.fits(room, 1.0, 0.2))
        # A box over the column, big enough for the column to sit between sampled points.
        _x, y = room.label
        self.assertFalse(rooms.fits(room, 10, 2 * abs(3.75 - y) * 1.5))

    def test_wall_too_short_to_measure_is_ignored(self):
        project = Project()
        for line in BOX:
            walls.add_wall(project, *line, 0.2, 2.8)
        short = replace(next(iter(project.walls.values())), id=99, start=(2, 0), end=(2, 1e-200))
        self.areas(rooms.find([*project.walls.values(), short]), [3.8 * 2.8])

    def test_drawing_direction_does_not_matter(self):
        self.areas(build(*[(b, a) for a, b in reversed(BOX)]), [3.8 * 2.8])

    def test_open_walls_make_no_room(self):
        self.assertEqual(build(*BOX[:3]), [])
        self.assertEqual(build(), [])

    def test_partition_ending_on_the_middle_of_walls(self):
        self.areas(build(*BOX, ((1, 0), (1, 3))), [0.8 * 2.8, 2.8 * 2.8])

    def test_stub_wall_is_ignored(self):
        self.areas(build(*BOX, ((2, 0), (2, 1))), [3.8 * 2.8])

    def test_walls_that_cross_divide_the_room(self):
        found = build(*BOX, ((2, -1), (2, 4)), ((-1, 1.5), (5, 1.5)))
        self.areas(found, [1.8 * 1.3] * 4)

    def test_l_shape_has_its_label_inside(self):
        found = build(*loop((0, 0), (6, 0), (6, 1), (1, 1), (1, 6), (0, 6)))
        self.areas(found, [5.8 * 0.8 + 0.8 * 5.0])
        x, y = found[0].label
        self.assertTrue(x < 0.9 or y < 0.9, found[0].label)

    def test_thickness_that_changes_along_a_side(self):
        sides = [((0, 0), (2, 0)), ((2, 0), (4, 0), 0.4), *BOX[1:]]
        self.areas(build(*sides), [3.8 * 2.8 - 0.1 * 1.9])

    def test_free_standing_walls_inside_are_taken_out(self):
        inner = loop((1, 1), (2, 1), (2, 2), (1, 2))
        found = build(*BOX, *inner)
        self.areas(found, [0.8 * 0.8, 3.8 * 2.8 - 1.2 * 1.2])
        big = max(found, key=lambda r: r.area)
        self.assertEqual(len(big.holes), 1)
        x, y = big.label
        self.assertFalse(0.9 < x < 2.1 and 0.9 < y < 2.1, big.label)

    def test_wall_joining_an_inner_room_to_the_outer_one(self):
        inner = loop((1, 1), (2, 1), (2, 2), (1, 2))
        found = build(*BOX, *inner, ((0, 1), (1, 1)))
        self.areas(found, [0.8 * 0.8, 3.8 * 2.8 - 1.2 * 1.2])

    def test_walls_drawn_twice_count_once(self):
        self.areas(build(*BOX, ((0, 0), (4, 0)), ((1, 0), (3, 0))), [3.8 * 2.8])

    def test_no_room_inside_walls_thicker_than_the_space(self):
        tiny = loop((0, 0), (0.2, 0), (0.2, 0.2), (0, 0.2))
        self.assertEqual(build(*tiny, thickness=1.0), [])

    def test_far_from_the_origin(self):
        far = [((a[0] + 1e5, a[1] + 1e5), (b[0] + 1e5, b[1] + 1e5)) for a, b in BOX]
        self.areas(build(*far), [3.8 * 2.8])


if __name__ == "__main__":
    unittest.main()
