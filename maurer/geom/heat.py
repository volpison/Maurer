# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Measures each room and estimates its temperature over one sunny day."""

from dataclasses import dataclass, replace
from datetime import date
from math import dist

import numpy as np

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
    walls: float  # every wall face in the room, all windows left out
    outside_walls: float  # the part of it with outdoors behind
    glass: float  # windows to outdoors
    panes: tuple  # ((window id, turned), area of it in this room)


@dataclass(frozen=True)
class RoomHeat:
    surfaces: Surfaces
    temperatures: tuple  # degrees C at the end of each step, from midnight
    low: float
    high: float
    high_at: int  # minutes after midnight
    sun: float  # kWh of sun heat let in over the day
    stored: float  # kWh taken up between the coolest and warmest moments


@dataclass(frozen=True)
class Prepared:
    """The slow part, which depends only on the building, the place and the day."""

    rooms: list  # Surfaces
    gains: list  # for each room, the sun heat let in at each step, in watts


def measure(project: Project, seen: list[sunlight.Window]) -> list[Surfaces]:
    """The surfaces of every room. seen is what sunlight.windows() found.

    A wall can have outdoors on one side along one room and on the other side further on.
    "turned" marks glass that looks the opposite way to what its window in seen says.

    A window on a wall that runs past a partition is shared out by the width in each room;
    the part hidden behind the partition belongs to neither.
    """
    facing = {w.id: w.out for w in seen}
    found = []
    for level_id in sorted({w.level_id for w in project.walls.values()},
                           key=lambda i: project.levels[i].elevation):
        walls = [w for w in project.walls.values() if w.level_id == level_id]
        floor = rooms.find(walls)
        for room in floor:
            length = face = outside = holes = 0.0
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
                    cut = {o.id: _width_beside(o, wall, a, b) * o.height
                           for o in project.openings.values()
                           if o.wall_id == wall.id and o.kind == "window"}
                    holes += sum(cut.values())  # doors count as wall
                    if not any(rooms.contains(other, across) for other in floor):
                        outside += long * wall.height
                        for i, area in cut.items():
                            if i in facing and area > 0:
                                x, y = facing[i]  # outdoors is on the right of a to b
                                key = (i, x * (b[1] - a[1]) - y * (b[0] - a[0]) < 0)
                                panes[key] = panes.get(key, 0.0) + area
            if not length:  # no wall could be matched to its outline
                continue
            glass = sum(panes.values())
            found.append(Surfaces(level_id, room, room.area * face / length,
                                  face - holes, outside - glass, glass, tuple(panes.items())))
    return found


def _turned(window: sunlight.Window, thickness: float) -> sunlight.Window:
    """The same opening seen from the other face of its wall."""
    out = (-window.out[0], -window.out[1])
    return replace(window, out=out, points=window.points + (thickness + 0.004) * np.array(
        [*out, 0.0]))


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


def views(project: Project, seen: list[sunlight.Window]) -> tuple[list, list, dict]:
    """The rooms' surfaces and the windows to follow the sun through for them.

    Returns (surfaces, looking, index). looking starts with seen, followed by any turned
    windows; index gives the place in it of each pane's (window id, turned).
    """
    measured = measure(project, seen)
    looking = list(seen)
    index = {(window.id, False): i for i, window in enumerate(seen)}
    by_id = {window.id: window for window in seen}
    for key in sorted({key for surfaces in measured for key, _area in surfaces.panes}):
        if key not in index:
            wall = project.walls[project.openings[key[0]].wall_id]
            index[key] = len(looking)
            looking.append(_turned(by_id[key[0]], wall.thickness))
    return measured, looking, index


def room_energy(measured: list, looking: list, index: dict, results: list) -> list[list[float]]:
    """For each room, the kWh through its share of the windows on each day of the study.

    results is sunlight.study() of looking.
    """
    days = len(results[0]) if results else 0
    totals = []
    for surfaces in measured:
        total = [0.0] * days
        for key, area in surfaces.panes:
            i = index[key]
            for day in range(days):
                total[day] += results[i][day].energy * area / looking[i].area
        totals.append(total)
    return totals


def prepare(project: Project, site: Site, day: date, keep_going=None) -> Prepared | None:
    """Measure every room and follow the sun through its windows.

    keep_going(done, total) is called after each window; False stops and returns None.
    """
    seen, _others = sunlight.windows(project)
    measured, looking, index = views(project, seen)
    power = sunlight.power(project, site, looking, day, keep_going)
    if power is None:
        return None
    found = []
    for surfaces in measured:
        gains = [0.0] * sunlight.STEPS
        for key, area in surfaces.panes:
            row = power[index[key]]
            share = thermal.GLASS_SOLAR_FACTOR * area / looking[index[key]].area
            gains = [total + share * float(watts) for total, watts in zip(gains, row, strict=True)]
        found.append(gains)
    return Prepared(measured, found)


def outdoors(low: float, high: float) -> list[float]:
    """The outdoor temperature in the middle of each step."""
    return [thermal.outdoor((step + 0.5) * sunlight.STEP, low, high)
            for step in range(sunlight.STEPS)]


def solve(prepared: Prepared, low: float, high: float, construction: thermal.Construction,
          windows_open: bool) -> list[RoomHeat]:
    """Every room's temperature over a sunny day that repeats.

    low and high are the outdoor extremes in degrees C. construction is used for all walls.
    """
    outside = outdoors(low, high)
    changes = thermal.AIR_CHANGES_OPEN if windows_open else thermal.AIR_CHANGES_CLOSED
    results = []
    for surfaces, gains in zip(prepared.rooms, prepared.gains, strict=True):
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


def estimate(project: Project, site: Site, day: date, low: float, high: float,
             construction: thermal.Construction, windows_open: bool,
             keep_going=None) -> list[RoomHeat] | None:
    """prepare() and solve() in one go; None when keep_going stopped it."""
    prepared = prepare(project, site, day, keep_going)
    return None if prepared is None else solve(prepared, low, high, construction, windows_open)
