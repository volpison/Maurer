# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
import unittest
from dataclasses import replace
from datetime import date

from maurer.core import openings, sun
from maurer.core.model import Level, Project, Site, Slab, Wall
from maurer.geom import sunlight

HOUSE = Site(-23.0, -50.0, -3.0, 0.0)
JUNE, DECEMBER = date(2026, 6, 21), date(2026, 12, 21)


def room(*extra_walls, north=0.0):
    """A 4 m square room with one window in each wall."""
    corners = [(0, 0), (4, 0), (4, 4), (0, 4)]
    built = [Wall(i + 2, 1, a, b, 0.2, 2.8)
             for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True))]
    built += [Wall(20 + i, 1, a, b, 0.2, 6.0) for i, (a, b) in enumerate(extra_walls)]
    project = Project(levels={1: Level(1, "Ground floor", 0.0)},
                      walls={w.id: w for w in built}, next_id=30)
    for wall in built[:4]:
        assert openings.add(project, openings.draft(project, wall.id, "window", 2.0)) is None
    return project


def measure(project, day, site=HOUSE):
    """Sunlight by the direction each window faces."""
    seen, _others = sunlight.windows(project)
    results = sunlight.study(project, site, seen, [day])
    return {sun.compass(sunlight.bearing(w, site.north)): row[0]
            for w, row in zip(seen, results, strict=True)}


class SunlightTests(unittest.TestCase):
    def test_windows_face_away_from_their_room(self):
        seen, others = sunlight.windows(room())
        self.assertEqual(others, 0)
        self.assertEqual([sun.compass(sunlight.bearing(w, 0)) for w in seen],
                         ["south", "east", "north", "west"])
        self.assertEqual(sun.compass(sunlight.bearing(seen[0], 90)), "east")

    def test_windows_not_on_an_outside_wall_are_counted_apart(self):
        project = room()
        walls_left = {i: w for i, w in project.walls.items() if i != 2}
        project.walls = walls_left
        project.openings = {i: o for i, o in project.openings.items() if o.wall_id in walls_left}
        self.assertEqual(sunlight.windows(project), ([], 3))

    def test_a_very_narrow_room_still_counts(self):
        corners = [(0, 0), (4, 0), (4, 0.23), (0, 0.23)]
        built = {i + 2: Wall(i + 2, 1, a, b, 0.2, 2.8)
                 for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True))}
        project = Project(walls=built, next_id=30)
        for wall in (2, 4):
            openings.add(project, openings.draft(project, wall, "window", 2.0))
        self.assertEqual((len(sunlight.windows(project)[0]), sunlight.windows(project)[1]), (2, 0))

    def test_the_same_far_from_the_origin(self):
        near, far = room(), room()
        far.walls = {i: replace(w, start=(w.start[0] + 1e6, w.start[1] + 1e6),
                                end=(w.end[0] + 1e6, w.end[1] + 1e6))
                     for i, w in far.walls.items()}
        here, there = measure(near, DECEMBER), measure(far, DECEMBER)
        for side, result in here.items():
            self.assertAlmostEqual(result.hours, there[side].hours, delta=0.2)
            self.assertAlmostEqual(result.energy, there[side].energy, delta=0.02)

    def test_the_study_reports_progress_and_can_be_stopped(self):
        project = room()
        seen, _others = sunlight.windows(project)
        calls = []
        sunlight.study(project, HOUSE, seen, [JUNE, DECEMBER], lambda *a: calls.append(a) or True)
        self.assertEqual(calls[-1], (8, 8))
        self.assertIsNone(sunlight.study(project, HOUSE, seen, [JUNE], lambda *_: False))

    def test_seasons_south_of_the_equator(self):
        june, december = measure(room(), JUNE), measure(room(), DECEMBER)
        self.assertGreater(june["north"].energy, 5 * june["south"].energy)
        self.assertGreater(june["north"].energy, december["north"].energy)
        self.assertEqual(june["south"].energy, 0)
        self.assertGreater(december["south"].hours, 0)
        self.assertGreater(june["north"].hours, 8)

    def test_a_tall_wall_outside_shades_a_window(self):
        open_sky = measure(room(), JUNE)
        walled = measure(room(((-3, 4.6), (7, 4.6))), JUNE)
        self.assertLess(walled["north"].energy, 0.2 * open_sky["north"].energy)
        self.assertEqual(walled["south"], open_sky["south"])

    def test_an_eave_above_shades_the_high_summer_sun(self):
        def with_eave():
            project = room()
            project.levels[30] = Level(30, "Roof", 2.95)
            project.slabs[31] = Slab(31, 30, ((-1.5, -1.5), (5.5, -1.5), (5.5, 5.5), (-1.5, 5.5)),
                                     0.15)
            return project

        bare, shaded = measure(room(), DECEMBER), measure(with_eave(), DECEMBER)
        self.assertLess(shaded["east"].energy, bare["east"].energy)

    def test_energy_is_no_more_than_the_clear_sky_allows(self):
        for result in measure(room(), JUNE).values():
            self.assertLessEqual(result.energy, result.hours * 1.2 * 1.2 * 1.1)

    def test_direct_sun_power(self):
        self.assertEqual(sun.direct_normal(-1), 0)
        self.assertAlmostEqual(sun.direct_normal(90), 947, delta=2)
        self.assertLess(sun.direct_normal(5), sun.direct_normal(30))


if __name__ == "__main__":
    unittest.main()
