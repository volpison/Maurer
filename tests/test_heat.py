# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest
from datetime import date

from test_sunlight import HOUSE, room

from maurer.core import openings, thermal
from maurer.core.model import Project, Wall
from maurer.geom import heat, sunlight

JUNE = date(2026, 6, 21)


def estimate(project, walls=thermal.BRICK, windows_open=False, low=15.0, high=27.0):
    return heat.estimate(project, HOUSE, JUNE, low, high, walls, windows_open)


class SettledDayTests(unittest.TestCase):
    def test_no_sun_and_steady_weather_ends_at_the_outdoor_temperature(self):
        for value in thermal.settled_day([0] * 144, [20] * 144, 50, 1e7, 600):
            self.assertAlmostEqual(value, 20)

    def test_a_steady_gain_settles_above_outdoors_by_gain_over_loss(self):
        for value in thermal.settled_day([500] * 144, [20] * 144, 50, 1e7, 600):
            self.assertAlmostEqual(value, 30)

    def test_the_day_ends_where_it_began(self):
        gains = [1000 if 60 <= step < 90 else 0 for step in range(144)]
        found = thermal.settled_day(gains, [20] * 144, 40, 3e7, 600)
        again = thermal.settled_day(gains * 2, [20] * 288, 40, 3e7, 600)
        self.assertAlmostEqual(found[-1], again[143])
        self.assertAlmostEqual(sum(found) / 144, 20 + sum(gains) / 144 / 40, delta=0.05)

    def test_more_mass_swings_less_and_peaks_later(self):
        outside = [thermal.outdoor(step * 10 + 5, 15, 27) for step in range(144)]
        light = thermal.settled_day([0] * 144, outside, 100, 2e6, 600)
        heavy = thermal.settled_day([0] * 144, outside, 100, 2e7, 600)
        self.assertLess(max(heavy) - min(heavy), max(light) - min(light))
        self.assertGreater(heavy.index(max(heavy)), light.index(max(light)))

    def test_outdoors_is_coldest_at_six_and_warmest_at_three(self):
        day = [thermal.outdoor(minute, 10, 30) for minute in range(24 * 60)]
        self.assertAlmostEqual(day[thermal.COLDEST], 10)
        self.assertAlmostEqual(day[thermal.WARMEST], 30)
        self.assertEqual((min(day), max(day)), (day[thermal.COLDEST], day[thermal.WARMEST]))
        self.assertAlmostEqual(day[0], day[-1], delta=0.05)


class RoomTests(unittest.TestCase):
    def test_the_surfaces_of_a_square_room(self):
        project = room()
        seen, _others = sunlight.windows(project)
        (found,) = heat.measure(project, seen)
        faces = 4 * 3.8 * 2.8
        glass = sum(o.width * o.height for o in project.openings.values())
        self.assertAlmostEqual(found.volume, 3.8 * 3.8 * 2.8)
        self.assertAlmostEqual(found.glass, glass)
        self.assertAlmostEqual(found.walls, faces - glass)
        self.assertAlmostEqual(found.outside_walls, faces - glass)

    def test_a_wall_between_two_rooms_does_not_face_outdoors(self):
        ends = [((0, 0), (4, 0)), ((4, 0), (8, 0)), ((8, 0), (8, 4)), ((8, 4), (4, 4)),
                ((4, 4), (0, 4)), ((0, 4), (0, 0)), ((4, 0), (4, 4))]
        walls = {i + 2: Wall(i + 2, 1, a, b, 0.2, 2.8) for i, (a, b) in enumerate(ends)}
        project = Project(walls=walls, next_id=30)
        found = heat.measure(project, [])
        self.assertEqual(len(found), 2)
        for side in found:
            self.assertAlmostEqual(side.walls - side.outside_walls, 3.8 * 2.8)

    def test_every_side_of_a_slanted_room_finds_its_wall(self):
        corners = [(0, 0), (5, 1), (3.5, 4.5), (-0.5, 3)]
        walls = {i + 2: Wall(i + 2, 1, a, b, 0.1 + 0.05 * i, 3.0)
                 for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True))}
        (found,) = heat.measure(Project(walls=walls, next_id=30), [])
        self.assertAlmostEqual(found.walls, found.room.perimeter * 3.0)
        self.assertAlmostEqual(found.outside_walls, found.walls)

    def test_the_sun_heat_is_what_the_glass_lets_through(self):
        project = room()
        (found,) = estimate(project)
        seen, _others = sunlight.windows(project)
        opening = sum(row[0].energy for row in sunlight.study(project, HOUSE, seen, [JUNE]))
        self.assertAlmostEqual(found.sun, thermal.GLASS_SOLAR_FACTOR * opening)

    def test_the_sun_warms_the_room_above_the_outdoor_average(self):
        (found,) = estimate(room())
        self.assertGreater(sum(found.temperatures) / 144, 21.5)
        self.assertGreater(found.stored, 0)
        self.assertEqual(found.temperatures[found.high_at // sunlight.STEP - 1], found.high)

    def test_lightweight_walls_swing_more_than_brick(self):
        (brick,), (light,) = estimate(room()), estimate(room(), thermal.LIGHTWEIGHT)
        self.assertGreater(light.high - light.low, brick.high - brick.low)

    def test_open_windows_bring_the_room_closer_to_outdoors(self):
        (closed,), (opened,) = estimate(room()), estimate(room(), windows_open=True)
        self.assertLess(opened.high, closed.high)

    def test_a_room_without_windows_stays_within_the_outdoor_range(self):
        project = room()
        project.openings = {}
        (found,) = estimate(project)
        self.assertEqual(found.sun, 0)
        self.assertGreater(found.low, 15)
        self.assertLess(found.high, 27)

    def test_a_door_counts_as_wall(self):
        project = room()
        project.openings = {}
        openings.add(project, openings.draft(project, 2, "door", 2.0))
        (found,) = heat.measure(project, sunlight.windows(project)[0])
        self.assertAlmostEqual(found.outside_walls, 4 * 3.8 * 2.8)

    def test_no_rooms_and_cancelling(self):
        self.assertEqual(estimate(Project()), [])
        self.assertIsNone(heat.estimate(room(), HOUSE, JUNE, 15, 27, thermal.BRICK, False,
                                        lambda *_: False))


if __name__ == "__main__":
    unittest.main()
