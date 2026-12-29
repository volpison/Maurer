# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""How much direct sun comes in through the windows.

Rays go from a grid of points on the outer face of each window towards the sun; a point is
lit when its ray meets no wall or slab. The result is for an open window under a clear sky.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import atan2, degrees

import numpy as np

from maurer.core import openings, rooms, sun
from maurer.core.model import Project, Site
from maurer.geom.solids import project_mesh

STEP = 10  # minutes between two looks at the sun
STEPS = 24 * 60 // STEP  # looks in one day
GRID = 6  # points across and up each window
_EDGE = 1e-9


@dataclass(frozen=True)
class Window:
    id: int
    level_id: int
    room: rooms.Room  # the room at its middle, or the nearest to it
    out: tuple  # unit plan vector pointing outdoors
    area: float
    points: np.ndarray  # (GRID * GRID, 3), just outside the outer face


@dataclass(frozen=True)
class Sunlight:
    hours: float  # with sun on at least part of the window
    energy: float  # kWh through the opening


def bearing(window: Window, north: float) -> float:
    """Degrees clockwise from true north that the window faces."""
    return (degrees(atan2(*window.out)) - north) % 360


def windows(project: Project) -> tuple[list[Window], int]:
    """The windows with a room on one side only, and how many others there are."""
    levels = {w.level_id for w in project.walls.values()}
    floors = {level: rooms.find([w for w in project.walls.values() if w.level_id == level])
              for level in levels}
    found, others = [], 0
    for o in sorted(project.openings.values(), key=lambda o: o.id):
        if o.kind != "window":
            continue
        wall = project.walls[o.wall_id]
        start, end = np.array(wall.start, float), np.array(wall.end, float)
        along = (end - start) / np.linalg.norm(end - start)
        side = np.array([-along[1], along[0]])
        centre = np.array(openings.centre(wall, o.offset))
        reach = wall.thickness / 2 + 10 * rooms.TOLERANCE  # just past the face
        middle = (np.arange(GRID) + 0.5) / GRID
        # The middle may sit on a partition, so look beside it too, nearest first.
        for share in (0.5, *sorted(middle, key=lambda m: abs(m - 0.5)), 0.01, 0.99):
            spot = centre + (share - 0.5) * o.width * along
            behind = [next((room for room in floors[wall.level_id]
                            if rooms.contains(room, tuple(spot + sign * side * reach))), None)
                      for sign in (1, -1)]
            if (behind[0] is None) != (behind[1] is None):
                break
        else:  # indoors on both sides, or on neither
            others += 1
            continue
        out = -side if behind[0] is not None else side
        flat = (centre + np.outer((middle - 0.5) * o.width, along)
                + out * (wall.thickness / 2 + 0.002))
        foot = project.levels[wall.level_id].elevation + o.sill
        points = np.array([[x, y, foot + up * o.height] for up in middle for x, y in flat])
        found.append(Window(o.id, wall.level_id, behind[0] or behind[1], tuple(out),
                            o.width * o.height, points))
    return found, others


class _Blockers:
    """The triangles that can shade one flat surface, prepared for rays in any direction."""

    def __init__(self, triangles: np.ndarray, points: np.ndarray, out, weights=None):
        """points lie on the surface and out is its unit normal.

        weights is the share of the surface each point stands for; equal if not given.
        """
        out = np.asarray(out, float)
        ahead = (triangles @ out - (points @ out).min() > 1e-3).any(axis=1)
        triangles = triangles[ahead]  # what lies behind the surface cannot shade it
        corner = triangles[:, 0]
        self.first, self.second = triangles[:, 1] - corner, triangles[:, 2] - corner
        start = points[None, :, :] - corner[:, None, :]  # (triangles, points, 3)
        self.u = np.cross(self.second[:, None, :], start)
        self.v = np.cross(start, self.first[:, None, :])
        self.t = np.einsum("tpk,tk->tp", self.v, self.second)
        self.weights = np.full(len(points), 1 / len(points)) if weights is None else weights

    def lit(self, towards: np.ndarray) -> float:
        """The share of the surface that sees the sun in this direction."""
        if not len(self.first):
            return 1.0
        det = np.einsum("tk,tk->t", self.first, np.cross(towards, self.second))
        usable = np.abs(det) > 1e-12
        inverse = 1 / det[usable][:, None]
        u = (self.u[usable] @ towards) * inverse
        v = (self.v[usable] @ towards) * inverse
        hit = ((u >= -_EDGE) & (v >= -_EDGE) & (u + v <= 1 + _EDGE)
               & (self.t[usable] * inverse > 1e-4))
        return max(0.0, 1 - float(self.weights @ hit.any(axis=0)))


def _sky(site: Site, day: date) -> list:
    """For each step with the sun up: its number, the direction to it and its power."""
    found = []
    midnight = datetime.combine(day, time())
    for step in range(STEPS):
        azimuth, height = sun.position(site, midnight + timedelta(minutes=(step + 0.5) * STEP))
        if height > 0:
            found.append((step, np.array(sun.direction(azimuth, height, site.north)),
                          sun.direct_normal(height)))
    return found


def _blockers(triangles: np.ndarray, window: Window) -> _Blockers:
    return _Blockers(triangles, window.points, (*window.out, 0.0))


def _watts(blockers: _Blockers, window: Window, sky: list):
    """(step, share of the window lit, watts through it) while the sun is in front of it."""
    out = np.array([*window.out, 0.0])
    for step, towards, power in sky:
        facing = float(towards @ out)
        if facing > 0:
            share = blockers.lit(towards)
            yield step, share, power * facing * share * window.area


def _triangles(project: Project) -> np.ndarray:
    # Full precision: far from the origin, the display's 32 bits would move the walls.
    return project_mesh(project, dtype=float)[:, :3].reshape(-1, 3, 3)


def study(project: Project, site: Site, seen: list[Window], days,
          keep_going=None) -> list[list[Sunlight]] | None:
    """For each window, its sunlight on each of the days.

    keep_going(done, total) is called after each window-day; False stops and returns None.
    """
    triangles = _triangles(project)
    skies = [_sky(site, day) for day in days]
    results = []
    for number, window in enumerate(seen):
        blockers = _blockers(triangles, window)
        row = []
        for sky in skies:
            steps, energy = 0, 0.0
            for _step, share, watts in _watts(blockers, window, sky):
                steps += share > 0
                energy += watts
            row.append(Sunlight(steps * STEP / 60, energy * STEP / 60 / 1000))
            if keep_going and not keep_going(number * len(skies) + len(row),
                                             len(seen) * len(skies)):
                return None
        results.append(row)
    return results


def power(project: Project, site: Site, seen: list[Window], day: date,
          keep_going=None) -> np.ndarray | None:
    """Watts through each window at each step of the day: an array (windows, STEPS).

    keep_going(done, total) is called after each window; False stops and returns None.
    """
    triangles = _triangles(project)
    sky = _sky(site, day)
    found = np.zeros((len(seen), STEPS))
    for number, window in enumerate(seen):
        for step, _share, watts in _watts(_blockers(triangles, window), window, sky):
            found[number, step] = watts
        if keep_going and not keep_going(number + 1, len(seen)):
            return None
    return found


def on_surfaces(project: Project, site: Site, day: date, surfaces: list,
                keep_going=None) -> np.ndarray | None:
    """Watts per square metre of direct sun on each surface at each step: (surfaces, STEPS).

    Each surface is (points, unit normal) or (points, unit normal, weights), the weights
    being the share of the surface each point stands for. keep_going(done, total) is
    called after each one; False stops and returns None.
    """
    triangles = _triangles(project)
    sky = _sky(site, day)
    found = np.zeros((len(surfaces), STEPS))
    for number, (points, out, *weights) in enumerate(surfaces):
        blockers = _Blockers(triangles, points, out, *weights)
        for step, towards, power in sky:
            facing = float(towards @ np.asarray(out, float))
            if facing > 0:
                found[number, step] = power * facing * blockers.lit(towards)
        if keep_going and not keep_going(number + 1, len(surfaces)):
            return None
    return found


def through_the_year(year: int) -> list[date]:
    """The 21st of each month, close to the solstices and equinoxes where it matters."""
    return [date(year, month, 21) for month in range(1, 13)]
