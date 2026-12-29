# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Measures each room and estimates its temperature over one sunny day."""

from dataclasses import dataclass
from datetime import date
from math import dist

from maurer.core import rooms, thermal
from maurer.core.model import Project, Site
from maurer.geom import sunlight

_NEAR = 1e-3  # metres
_SECONDS = sunlight.STEP * 60


@dataclass(frozen=True)
class Surfaces:
    """What a room is made of. Areas are in square metres, measured inside."""

    level_id: int
    room: rooms.Room
    volume: float
    walls: float  # every wall face in the room, windows left out
    outside_walls: float  # the part of it with outdoors behind
    glass: float  # windows to outdoors
    panes: tuple  # (window id, area of it in this room)


@dataclass(frozen=True)
class RoomHeat:
    surfaces: Surfaces
    temperatures: tuple  # degrees C at the end of each step, from midnight
    low: float
    high: float
    high_at: int  # minutes after midnight
    sun: float  # kWh of sun heat let in over the day
    stored: float  # kWh taken up between the coolest and warmest moments


def measure(project: Project, seen: list[sunlight.Window]) -> list[Surfaces]:
    """The surfaces of every room. seen is what sunlight.windows() found.

    A window on a wall that runs past a partition is shared out by the width in each room;
    the part hidden behind the partition belongs to neither.
    """
    lit = {w.id for w in seen}
    found = []
    for level_id in sorted({w.level_id for w in project.walls.values()},
                           key=lambda i: project.levels[i].elevation):
        walls = [w for w in project.walls.values() if w.level_id == level_id]
        floor = rooms.find(walls)
        for room in floor:
            length = face = outside = 0.0
            panes = {}
            for ring in (room.outline, *room.holes):
                for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                    behind = _wall_behind(a, b, walls)
                    if behind is None:
                        continue
                    wall, across = behind
                    long = dist(a, b)
                    length += long
                    face += long * wall.height
                    if not any(rooms.contains(other, across) for other in floor):
                        outside += long * wall.height
                        for o in project.openings.values():
                            if o.wall_id == wall.id and o.id in lit:
                                area = _width_beside(o, wall, a, b) * o.height
                                if area > 0:
                                    panes[o.id] = panes.get(o.id, 0.0) + area
            if not length:  # no wall could be matched to its outline
                continue
            glass = sum(panes.values())
            found.append(Surfaces(level_id, room, room.area * face / length,
                                  face - glass, outside - glass, glass, tuple(panes.items())))
    return found


def _width_beside(opening, wall, a, b) -> float:
    """How much of the opening's width lies along the room face from a to b."""
    span = dist(wall.start, wall.end)
    ends = sorted(sum((p[i] - wall.start[i]) * (wall.end[i] - wall.start[i]) for i in (0, 1)) / span
                  for p in (a, b))
    half = opening.width / 2
    return max(0.0, min(ends[1], opening.offset + half) - max(ends[0], opening.offset - half))


def _wall_behind(a, b, walls):
    """The wall whose face runs from a to b, and a point just past its other face.

    The room's floor is on the left of a to b. None for the short step in a room's outline
    where two walls in line differ in thickness.
    """
    long = dist(a, b)
    if long < _NEAR:
        return None
    dx, dy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    best = None
    for wall in walls:
        span = dist(wall.start, wall.end)
        if span < _NEAR:
            continue
        ux, uy = ((wall.end[0] - wall.start[0]) / span, (wall.end[1] - wall.start[1]) / span)
        x, y = mid[0] - wall.start[0], mid[1] - wall.start[1]
        if (abs(ux * dy - uy * dx) < _NEAR and -_NEAR <= x * ux + y * uy <= span + _NEAR
                and abs(abs(x * uy - y * ux) - wall.thickness / 2) < _NEAR
                and (best is None or wall.thickness > best.thickness)):
            best = wall
    if best is None:
        return None
    reach = best.thickness + 10 * rooms.TOLERANCE
    return best, (mid[0] + dy * reach, mid[1] - dx * reach)


def estimate(project: Project, site: Site, day: date, low: float, high: float,
             construction: thermal.Construction, windows_open: bool,
             keep_going=None) -> list[RoomHeat] | None:
    """Every room's temperature over a sunny day that repeats.

    low and high are the outdoor extremes in degrees C. construction is used for all walls.
    keep_going(done, total) is called after each window; False stops and returns None.
    """
    seen, _others = sunlight.windows(project)
    power = sunlight.power(project, site, seen, day, keep_going)
    if power is None:
        return None
    outside = [thermal.outdoor((step + 0.5) * sunlight.STEP, low, high)
               for step in range(sunlight.STEPS)]
    changes = thermal.AIR_CHANGES_OPEN if windows_open else thermal.AIR_CHANGES_CLOSED
    through = {window.id: (window.area, row) for window, row in zip(seen, power, strict=True)}
    results = []
    for surfaces in measure(project, seen):
        gains = [0.0] * sunlight.STEPS
        for window_id, area in surfaces.panes:
            whole, row = through[window_id]
            share = thermal.GLASS_SOLAR_FACTOR * area / whole
            gains = [total + share * float(watts) for total, watts in zip(gains, row, strict=True)]
        loss = (construction.u * surfaces.outside_walls + thermal.GLASS_U * surfaces.glass
                + thermal.AIR_CAPACITY * 1000 * surfaces.volume * changes / 3600)
        # Each face of a wall gets half of it: the other half belongs to the other side.
        capacity = 1000 * (construction.capacity / 2 * surfaces.walls
                           + thermal.FLOOR_CAPACITY * surfaces.room.area
                           + thermal.AIR_CAPACITY * surfaces.volume)
        temperatures = thermal.settled_day(gains, outside, loss, capacity, _SECONDS)
        lowest, highest = min(temperatures), max(temperatures)
        results.append(RoomHeat(
            surfaces, tuple(temperatures), lowest, highest,
            (temperatures.index(highest) + 1) * sunlight.STEP % (24 * 60),
            sum(gains) * _SECONDS / 3.6e6, capacity * (highest - lowest) / 3.6e6))
    return results
