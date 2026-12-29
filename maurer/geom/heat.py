# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Measures each room and estimates its temperature over one sunny day."""

from dataclasses import dataclass, replace
from datetime import date
from math import dist

import numpy as np

from maurer.core import rooms, thermal
from maurer.core.model import Project, Site
from maurer.geom import regions, sunlight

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
    faces: tuple = ()  # for each outer wall face: (area without glass, points, normal, weights)
    roof: float = 0.0  # the part of the ceiling with no room above it
    roof_points: np.ndarray | None = None  # where to look at the sun on it
    roof_weights: np.ndarray | None = None  # the share of the roof each point stands for


@dataclass(frozen=True)
class RoomHeat:
    surfaces: Surfaces
    temperatures: tuple  # degrees C at the end of each step, from midnight
    low: float
    high: float
    high_at: int  # minutes after midnight
    sun: float  # kWh of sun heat let in through the windows over the day
    through_walls: float  # kWh more that the sun on the outer walls sends in
    through_roof: float  # kWh more that the sun on the roof sends in
    stored: float  # kWh taken up between the coolest and warmest moments


@dataclass(frozen=True)
class Prepared:
    """The slow part, which depends only on the building, the place and the day."""

    rooms: list  # Surfaces
    gains: list  # for each room, the sun heat let in at each step, in watts
    wall_sun: list  # for each room, the sun falling on its outer walls at each step, in watts
    roof_sun: list  # the same for its roof


def measure(project: Project, seen: list[sunlight.Window]) -> list[Surfaces]:
    """The surfaces of every room. seen is what sunlight.windows() found.

    A wall can have outdoors on one side along one room and on the other side further on.
    "turned" marks glass that looks the opposite way to what its window in seen says.

    A window on a wall that runs past a partition is shared out by the width in each room;
    the part hidden behind the partition belongs to neither.
    """
    facing = {w.id: w.out for w in seen}
    found = []
    levels = sorted({w.level_id for w in project.walls.values()},
                    key=lambda i: project.levels[i].elevation)
    on_level = {i: [w for w in project.walls.values() if w.level_id == i] for i in levels}
    floors = {i: rooms.find(on_level[i]) for i in levels}
    for level_id in levels:
        walls, floor = on_level[level_id], floors[level_id]
        elevation = project.levels[level_id].elevation
        above = [i for i in levels if project.levels[i].elevation > elevation]
        covers = [[r.outline, *r.holes] for i in above for r in floors[i]]
        covers += [[_footprint(w)] for i in above for w in on_level[i]
                   if dist(w.start, w.end) >= _NEAR]
        for room in floor:
            length = face = outside = holes = 0.0
            panes = {}
            faces = []
            top = 0.0
            for ring in (room.outline, *room.holes):
                for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
                    behind = _wall_behind(a, b, walls)
                    if behind is None:
                        continue
                    wall, across = behind
                    long = dist(a, b)
                    length += long
                    face += long * wall.height
                    top = max(top, wall.height)
                    windows = [o for o in project.openings.values()
                               if o.wall_id == wall.id and o.kind == "window"]
                    cut = {o.id: _width_beside(o, wall, a, b) * o.height for o in windows}
                    holes += sum(cut.values())  # doors count as wall
                    if not any(rooms.contains(other, across) for other in floor):
                        outside += long * wall.height
                        for i, area in cut.items():
                            if i in facing and area > 0:
                                x, y = facing[i]  # outdoors is on the right of a to b
                                key = (i, x * (b[1] - a[1]) - y * (b[0] - a[0]) < 0)
                                panes[key] = panes.get(key, 0.0) + area
                        faces += _face(elevation, a, b, wall,
                                       [o for o in windows if o.id in facing])
            if not length:  # no wall could be matched to its outline
                continue
            glass = sum(panes.values())
            roof, over, weights = _roof(project, room, elevation + top, covers)
            found.append(Surfaces(level_id, room, room.area * face / length,
                                  face - holes, outside - glass, glass, tuple(panes.items()),
                                  tuple(faces), roof, over, weights))
    return found


def _face(elevation: float, a, b, wall, windows: list) -> list:
    """The outer side of the wall behind the room face from a to b, its windows left out.

    Returns [(area, points, normal, weights)], or [] when the face is all glass.
    """
    long = dist(a, b)
    along = ((b[0] - a[0]) / long, (b[1] - a[1]) / long)
    holes = []
    for opening in windows:
        low, high = sorted(_from(a, along, _on_line(wall, opening.offset + side * opening.width / 2))
                           for side in (-1, 1))
        low, high = max(low, 0.0), min(high, long)
        top = min(opening.sill + opening.height, wall.height)
        if low < high and opening.sill < top:
            holes.append([_rectangle(low, opening.sill, high, top)])
    spots, areas = regions.samples(
        regions.left([_rectangle(0.0, 0.0, long, wall.height)], holes),
        long, wall.height, sunlight.GRID)
    if not len(areas):
        return []
    out = (along[1], -along[0])
    push = wall.thickness + 0.002
    points = [(a[0] + along[0] * s + out[0] * push, a[1] + along[1] * s + out[1] * push,
               elevation + up) for s, up in spots]
    area = float(areas.sum())
    return [(area, np.array(points), (*out, 0.0), areas / area)]


def _roof(project: Project, room: rooms.Room, ceiling: float, covers: list) -> tuple:
    """The area of the room's ceiling open to the sky, points on the roof over it, and the
    share of the area each point stands for.

    covers are the shapes of the rooms and walls on higher levels.
    """
    xs, ys = [p[0] for p in room.outline], [p[1] for p in room.outline]
    near = [c for c in covers
            if min(p[0] for p in c[0]) < max(xs) and max(p[0] for p in c[0]) > min(xs)
            and min(p[1] for p in c[0]) < max(ys) and max(p[1] for p in c[0]) > min(ys)]
    spots, areas = regions.samples(regions.left([room.outline, *room.holes], near),
                                   max(xs) - min(xs), max(ys) - min(ys), sunlight.GRID)
    if not len(areas):
        return 0.0, None, None
    slabs = sorted((project.levels[s.level_id].elevation - s.thickness,
                    project.levels[s.level_id].elevation, s.outline)
                   for s in project.slabs.values())
    points = []
    for x, y in spots:
        # A slab drawn as the roof must not shade itself, nor may slabs resting on it.
        # One with air under it is a canopy, and does.
        z, reach = ceiling, 0.5
        for bottom, top, outline in slabs:
            if bottom <= z + reach and top > z and regions.within((x, y), [outline]):
                z, reach = top, _NEAR
        points.append((x, y, z + 0.01))
    area = float(areas.sum())
    return area, np.array(points), areas / area


def _rectangle(x0: float, y0: float, x1: float, y1: float) -> tuple:
    return (x0, y0), (x1, y0), (x1, y1), (x0, y1)


def _on_line(wall, offset: float) -> tuple:
    """The point on the wall's centre line that far from its start."""
    share = offset / dist(wall.start, wall.end)
    return tuple(wall.start[i] + (wall.end[i] - wall.start[i]) * share for i in (0, 1))


def _from(a, along, point) -> float:
    """How far along the face from a the point lies."""
    return (point[0] - a[0]) * along[0] + (point[1] - a[1]) * along[1]


def _footprint(wall) -> tuple:
    """The wall as seen from above."""
    span = dist(wall.start, wall.end)
    half = wall.thickness / 2
    x = -(wall.end[1] - wall.start[1]) / span * half
    y = (wall.end[0] - wall.start[0]) / span * half
    (ax, ay), (bx, by) = wall.start, wall.end
    return (ax + x, ay + y), (bx + x, by + y), (bx - x, by - y), (ax - x, ay - y)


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
    """Measure every room and follow the sun on its windows, outer walls and roof.

    keep_going(done, total) is called after each surface; False stops and returns None.
    """
    seen, _others = sunlight.windows(project)
    measured, looking, index = views(project, seen)
    surfaces = [face[1:] for s in measured for face in s.faces]
    surfaces += [(s.roof_points, (0.0, 0.0, 1.0), s.roof_weights) for s in measured if s.roof]
    total = len(looking) + len(surfaces)

    def report(before):
        return keep_going and (lambda done, _of: keep_going(before + done, total))

    power = sunlight.power(project, site, looking, day, report(0))
    if power is None:
        return None
    falling = sunlight.on_surfaces(project, site, day, surfaces, report(len(looking)))
    if falling is None:
        return None
    rows = iter(falling)
    on_walls = [sum((face[0] * next(rows) for face in s.faces),
                    np.zeros(sunlight.STEPS)) for s in measured]
    on_roof = [s.roof * next(rows) if s.roof else np.zeros(sunlight.STEPS) for s in measured]
    found = []
    for room in measured:
        gains = [0.0] * sunlight.STEPS
        for key, area in room.panes:
            row = power[index[key]]
            share = thermal.GLASS_SOLAR_FACTOR * area / looking[index[key]].area
            gains = [so_far + share * float(watts)
                     for so_far, watts in zip(gains, row, strict=True)]
        found.append(gains)
    return Prepared(measured, found, on_walls, on_roof)


def outdoors(low: float, high: float) -> list[float]:
    """The outdoor temperature in the middle of each step."""
    return [thermal.outdoor((step + 0.5) * sunlight.STEP, low, high)
            for step in range(sunlight.STEPS)]


def solve(prepared: Prepared, low: float, high: float, construction: thermal.Construction,
          windows_open: bool, roof: thermal.Construction | None = None,
          wall_colour: float = 0.0, roof_colour: float = 0.0) -> list[RoomHeat]:
    """Every room's temperature over a sunny day that repeats.

    low and high are the outdoor extremes in degrees C. construction is used for all walls
    and roof for all roofs; without a roof, ceilings exchange no heat. The colours are the
    share of the sun that the outer surfaces absorb.
    """
    outside = outdoors(low, high)
    changes = thermal.AIR_CHANGES_OPEN if windows_open else thermal.AIR_CHANGES_CLOSED
    results = []
    for surfaces, glazed, on_walls, on_roof in zip(
            prepared.rooms, prepared.gains, prepared.wall_sun, prepared.roof_sun, strict=True):
        # Sun on an outer surface acts like warmer air outside it, by colour x resistance x sun.
        walls_in = construction.u * wall_colour * thermal.OUTSIDE_RESISTANCE * on_walls
        roof_u, roof_area = (roof.u, surfaces.roof) if roof else (0.0, 0.0)
        roof_in = roof_u * roof_colour * thermal.OUTSIDE_RESISTANCE * on_roof
        gains = [float(g + w + r) for g, w, r in zip(glazed, walls_in, roof_in, strict=True)]
        loss = (construction.u * surfaces.outside_walls + thermal.GLASS_U * surfaces.glass
                + roof_u * roof_area
                + thermal.AIR_CAPACITY * 1000 * surfaces.volume * changes / 3600)
        # Each face of a wall or roof gets half of it: the other half belongs to the other side.
        capacity = 1000 * (construction.capacity / 2 * surfaces.walls
                           + (roof.capacity / 2 * roof_area if roof else 0.0)
                           + thermal.FLOOR_CAPACITY * surfaces.room.area
                           + thermal.AIR_CAPACITY * surfaces.volume)
        temperatures = thermal.settled_day(gains, outside, loss, capacity, _SECONDS)
        lowest, highest = min(temperatures), max(temperatures)
        results.append(RoomHeat(
            surfaces, tuple(temperatures), lowest, highest,
            (temperatures.index(highest) + 1) * sunlight.STEP % (24 * 60),
            sum(glazed) * _SECONDS / 3.6e6, float(sum(walls_in)) * _SECONDS / 3.6e6,
            float(sum(roof_in)) * _SECONDS / 3.6e6, capacity * (highest - lowest) / 3.6e6))
    return results


def estimate(project: Project, site: Site, day: date, low: float, high: float,
             construction: thermal.Construction, windows_open: bool,
             keep_going=None) -> list[RoomHeat] | None:
    """prepare() and solve() in one go; None when keep_going stopped it."""
    prepared = prepare(project, site, day, keep_going)
    return None if prepared is None else solve(prepared, low, high, construction, windows_open)
