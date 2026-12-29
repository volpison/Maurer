# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest
from dataclasses import replace
from datetime import date
from unittest import mock

from test_sunlight import HOUSE, room

from maurer.core import openings, thermal
from maurer.core.model import Level, Project, Slab, Wall
from maurer.geom import heat, sunlight

JUNE = date(2026, 6, 21)


def estimate(project, walls=thermal.BRICK, windows_open=False, low=15.0, high=27.0):
    return heat.estimate(project, HOUSE, JUNE, low, high, walls, windows_open)


def partitioned(*cuts):
    """A 6 m by 4 m rectangle, split by walls at these x; wall 4 is the whole north side."""
    ends = [((0, 0), (6, 0)), ((6, 0), (6, 4)), ((6, 4), (0, 4)), ((0, 4), (0, 0))]
    ends += [((x, 0), (x, 4)) for x in cuts]
    walls = {i + 2: Wall(i + 2, 1, a, b, 0.2, 2.8) for i, (a, b) in enumerate(ends)}
    return Project(walls=walls, next_id=30)


def opening(project, wall, offset, width):
    made = replace(openings.draft(project, wall, "window", offset), width=width, height=1.2)
    assert openings.add(project, made) is None


def two_storeys(upper_width):
    """A 6 m by 4 m room with another above it, as wide as upper_width."""
    project = partitioned()
    project.levels[50] = Level(50, "Level 2", 2.8)
    corners = [(0, 0), (upper_width, 0), (upper_width, 4), (0, 4)]
    for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True)):
        project.walls[60 + i] = Wall(60 + i, 50, a, b, 0.2, 2.8)
    project.next_id = 100
    return project


def by_x(found):
    return sorted(found, key=lambda r: r.surfaces.room.label[0])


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

    def test_a_window_past_partitions_is_shared_between_the_rooms(self):
        project = partitioned(2.5, 3.5)
        opening(project, 4, offset=3.0, width=4.0)
        found = estimate(project)
        # Inside faces: 0.1 to 2.4, 2.6 to 3.4, 3.6 to 5.9; the window runs from 1 to 5.
        for side, glass in zip(by_x(found), (1.4, 0.8, 1.4), strict=True):
            self.assertAlmostEqual(side.surfaces.glass, glass * 1.2)
            self.assertGreater(side.surfaces.outside_walls, 0)
        left, middle, right = by_x(found)
        self.assertAlmostEqual(left.sun / middle.sun, 1.4 / 0.8, delta=0.05)
        self.assertAlmostEqual(left.sun, right.sun, delta=0.05 * left.sun)

    def test_a_window_centred_on_a_partition_still_lights_both_rooms(self):
        project = partitioned(3.0)
        opening(project, 4, offset=3.0, width=2.0)
        self.assertEqual(sunlight.windows(project)[1], 0)
        found = estimate(project)
        self.assertEqual(len(found), 2)
        for side in found:
            self.assertAlmostEqual(side.surfaces.glass, 0.9 * 1.2)
            self.assertGreater(side.sun, 0)

    def test_one_window_can_face_two_ways(self):
        # The wall along y = 0 has a room above it on the left and below it on the right.
        ends = [((0, 0), (8, 0)), ((0, 0), (0, 4)), ((0, 4), (4, 4)), ((4, 4), (4, 0)),
                ((4, 0), (4, -4)), ((4, -4), (8, -4)), ((8, -4), (8, 0))]
        walls = {i + 2: Wall(i + 2, 1, a, b, 0.2, 2.8) for i, (a, b) in enumerate(ends)}
        project = Project(walls=walls, next_id=30)
        opening(project, 2, offset=4.0, width=3.0)
        left, right = by_x(estimate(project))
        self.assertAlmostEqual(left.surfaces.glass, right.surfaces.glass)
        # In June, south of the equator, only the room whose glass looks north gets sun.
        self.assertEqual(left.sun, 0)  # its glass looks south
        self.assertGreater(right.sun, 1)

    def test_a_window_wider_than_a_very_thick_partition_is_found(self):
        project = partitioned(3.0)
        project.walls[6] = replace(project.walls[6], thickness=1.1)
        opening(project, 4, offset=3.0, width=1.2)
        self.assertEqual(sunlight.windows(project)[1], 0)
        found = estimate(project)
        self.assertEqual(len(found), 2)
        for side in found:
            self.assertAlmostEqual(side.surfaces.glass, 0.05 * 1.2)

    def test_a_window_between_two_rooms_leaves_less_wall(self):
        project = partitioned(3.0)
        before = heat.measure(project, [])
        opening(project, 6, offset=2.0, width=2.0)  # wall 6 is the partition
        for bare, holed in zip(before, heat.measure(project, []), strict=True):
            self.assertAlmostEqual(bare.walls - holed.walls, 2.0 * 1.2)
            self.assertEqual((holed.glass, holed.outside_walls), (0, bare.outside_walls))

    def test_room_totals_split_a_shared_window(self):
        project = partitioned(2.5, 3.5)
        opening(project, 4, offset=3.0, width=4.0)
        measured, looking, index = heat.views(project, sunlight.windows(project)[0])
        results = sunlight.study(project, HOUSE, looking, [JUNE])
        rooms = heat.room_energy(measured, looking, index, results)
        found = [day[0] for _x, day in sorted(
            (s.room.label[0], day) for s, day in zip(measured, rooms, strict=True))]
        for energy, width in zip(found, (1.4, 0.8, 1.4), strict=True):
            self.assertAlmostEqual(energy, results[0][0].energy * width / 4.0)

    def test_the_outer_walls_and_roof_of_a_square_room(self):
        (found,) = heat.measure(room(), sunlight.windows(room())[0])
        self.assertEqual(len(found.faces), 4)
        self.assertAlmostEqual(sum(face[0] for face in found.faces), found.outside_walls)
        self.assertAlmostEqual(found.roof, found.room.area)

    def test_a_room_above_covers_the_ceiling(self):
        project = two_storeys(upper_width=6.0)
        below, above = sorted(heat.measure(project, []), key=lambda s: s.level_id)
        self.assertEqual(below.roof, 0)
        self.assertAlmostEqual(above.roof, above.room.area)

    def test_a_smaller_room_above_leaves_part_of_the_roof_bare(self):
        project = two_storeys(upper_width=3.0)
        below, _above = sorted(heat.measure(project, []), key=lambda s: s.level_id)
        self.assertAlmostEqual(below.roof / below.room.area, 0.5, delta=0.1)

    def test_in_june_the_north_face_gets_the_sun_and_the_south_none(self):
        prepared = heat.prepare(room(), HOUSE, JUNE)
        (found,) = prepared.rooms
        falling = sunlight.on_surfaces(room(), HOUSE, JUNE,
                                       [face[1:] for face in found.faces])
        by_north = {round(face[2][1]): row.sum() for face, row
                    in zip(found.faces, falling, strict=True) if round(face[2][1])}
        self.assertGreater(by_north[1], 0)
        self.assertEqual(by_north[-1], 0)

    def test_a_tall_wall_to_the_north_shades_the_outer_walls(self):
        open_sky = heat.prepare(room(), HOUSE, JUNE)
        shaded = room(((-3, 5), (7, 5)))
        shaded.walls[max(shaded.walls)] = replace(shaded.walls[max(shaded.walls)], height=12.0)
        self.assertLess(heat.prepare(shaded, HOUSE, JUNE).wall_sun[0].sum(),
                        0.8 * open_sky.wall_sun[0].sum())

    def test_a_slab_drawn_as_the_roof_does_not_shade_it(self):
        bare = heat.prepare(room(), HOUSE, JUNE)
        project = room()
        project.levels[99] = Level(99, "Roof", 2.95)
        project.slabs[98] = Slab(98, 99, ((-1, -1), (5, -1), (5, 5), (-1, 5)), 0.15)
        covered = heat.prepare(project, HOUSE, JUNE)
        self.assertGreater(bare.roof_sun[0].sum(), 0)
        self.assertAlmostEqual(covered.roof_sun[0].sum(), bare.roof_sun[0].sum())

    def test_a_dark_roof_and_dark_walls_run_hotter_than_light_ones(self):
        prepared = heat.prepare(room(), HOUSE, JUNE)
        results = [heat.solve(prepared, 15, 27, thermal.BRICK, False, thermal.TILES_WOOD,
                              colour, colour)[0] for colour in (0.3, 0.7)]
        light, dark = results
        self.assertGreater(dark.high, light.high)
        self.assertAlmostEqual(dark.through_roof / light.through_roof, 0.7 / 0.3)
        self.assertAlmostEqual(dark.through_walls / light.through_walls, 0.7 / 0.3)
        self.assertEqual(dark.sun, light.sun)

    def test_without_a_roof_or_colours_nothing_comes_through_them(self):
        (found,) = estimate(room())
        self.assertEqual((found.through_walls, found.through_roof), (0, 0))

    def test_sun_on_a_window_does_not_count_as_sun_on_the_wall_around_it(self):
        # A screen with a slot lights part of the window and none of the wall beside it.
        project = room(((0, 4.4), (4, 4.4)))
        screen = max(project.walls)
        project.walls[screen] = replace(project.walls[screen], height=5.0)
        project.openings.clear()  # only the two windows below
        north = next(w.id for w in project.walls.values() if w.start[1] == w.end[1] == 4)
        for wall, offset, width, height, sill in ((north, 2.0, 2.5, 1.4, 0.7),
                                                  (screen, 2.0, 2.0, 0.6, 1.2)):
            made = replace(openings.draft(project, wall, "window", offset),
                           width=width, height=height, sill=sill)
            self.assertIsNone(openings.add(project, made))
        prepared = heat.prepare(project, HOUSE, JUNE)
        face = next(f for f in prepared.rooms[0].faces if round(f[2][1]) == 1)
        falling = sunlight.on_surfaces(project, HOUSE, JUNE, [face[1:]])
        self.assertGreater(prepared.gains[0][74], 0)
        self.assertEqual(falling[0][74], 0)

    def test_part_of_a_ceiling_under_a_room_above_has_an_exact_area(self):
        below, _above = sorted(heat.measure(two_storeys(upper_width=3.0), []),
                               key=lambda s: s.level_id)
        self.assertAlmostEqual(below.roof, (5.9 - 3.1) * 3.8)

    def test_a_narrow_bare_strip_still_has_a_roof_in_the_sun(self):
        project = two_storeys(upper_width=5.6)
        prepared = heat.prepare(project, HOUSE, JUNE)
        number, below = next((i, s) for i, s in enumerate(prepared.rooms) if s.level_id == 1)
        self.assertAlmostEqual(below.roof, (5.9 - 5.7) * 3.8)
        self.assertGreater(prepared.roof_sun[number].sum(), 0)

    def test_the_rooms_above_are_found_once_for_each_level(self):
        project = two_storeys(upper_width=6.0)
        project.walls[90] = Wall(90, 1, (3, 0), (3, 4), 0.2, 2.8)
        with mock.patch.object(heat.rooms, "find", wraps=heat.rooms.find) as find:
            heat.measure(project, [])
        self.assertEqual(find.call_count, 2)

    def test_a_canopy_above_a_roof_slab_still_shades_it(self):
        def roof_sun(*tops):
            project = room()
            for i, top in enumerate(tops):
                project.levels[90 + i] = Level(90 + i, f"Slab {i}", top)
                project.slabs[80 + i] = Slab(80 + i, 90 + i,
                                             ((-1, -1), (5, -1), (5, 5), (-1, 5)), 0.15)
            return heat.prepare(project, HOUSE, JUNE).roof_sun[0].sum()

        self.assertLess(roof_sun(2.95, 3.50), 0.5 * roof_sun(2.95))
        self.assertAlmostEqual(roof_sun(2.95, 3.10), roof_sun(2.95))  # one thicker roof

    def test_walls_above_cover_the_roof_right_into_their_outer_corners(self):
        project = two_storeys(upper_width=6.0)
        corners = [(1, 1), (4, 1), (4, 3), (1, 3)]
        for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True)):
            project.walls[60 + i] = Wall(60 + i, 50, a, b, 0.2, 2.8)
        below = min(heat.measure(project, []), key=lambda s: s.level_id)
        self.assertAlmostEqual(below.roof, 5.8 * 3.8 - 3.2 * 2.2)

    def test_edges_a_micrometre_apart_above_do_not_stop_the_measuring(self):
        project = partitioned()
        for i, x in enumerate((1.0, 1.000001)):
            project.levels[50 + i] = Level(50 + i, f"Level {i + 2}", 2.8 * (i + 1))
            project.walls[60 + i] = Wall(60 + i, 50 + i, (x, 1.1), (x + 1, 1.1), 0.2, 2.8)
        below = next(s for s in heat.measure(project, []) if s.level_id == 1)
        self.assertAlmostEqual(below.roof, 5.8 * 3.8 - 0.2, delta=1e-4)

    def test_no_rooms_and_cancelling(self):
        self.assertEqual(estimate(Project()), [])
        self.assertIsNone(heat.estimate(room(), HOUSE, JUNE, 15, 27, thermal.BRICK, False,
                                        lambda *_: False))


if __name__ == "__main__":
    unittest.main()
