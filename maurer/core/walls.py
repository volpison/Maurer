# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for walls: snapping, adding, changing, removing and measuring."""

from dataclasses import dataclass, replace
from math import dist

from maurer.core.model import Point, Project, Wall

MIN_LENGTH = 0.05
GRID = 0.25


def snap(point: Point, project: Project, reach: float, grid: float = GRID,
         levels=None, corners=()) -> Point:
    """The nearest wall end within reach, or else the nearest grid point.

    With levels, only the walls on those level IDs attract the point. Extra corners
    attract it just like wall ends do.
    """
    ends = [end for wall in project.walls.values() if levels is None or wall.level_id in levels
            for end in (wall.start, wall.end)]
    ends += corners
    nearest = min(ends, key=lambda end: dist(end, point), default=None)
    if nearest is not None and dist(nearest, point) <= reach:
        return nearest
    return (round(point[0] / grid) * grid, round(point[1] / grid) * grid)


def add_wall(project: Project, start: Point, end: Point,
             thickness: float, height: float, level_id: int | None = None) -> Wall | None:
    """Add a wall and return it; return None when it is too short to be a wall.

    Without a level, the wall goes on the lowest one.
    """
    if dist(start, end) < MIN_LENGTH:
        return None
    if level_id is None:
        level_id = min(project.levels.values(), key=lambda level: level.elevation).id
    elif level_id not in project.levels:
        raise ValueError("no such level")
    wall = Wall(project.next_id, level_id, start, end, thickness, height)
    project.walls[wall.id] = wall
    project.next_id += 1
    return wall


def change_wall(project: Project, wall_id: int, **changes) -> None:
    project.walls[wall_id] = replace(project.walls[wall_id], **changes)


def remove_wall(project: Project, wall_id: int) -> None:
    """Remove a wall together with its doors and windows."""
    del project.walls[wall_id]
    for opening in list(project.openings.values()):
        if opening.wall_id == wall_id:
            del project.openings[opening.id]


def length(wall: Wall) -> float:
    return dist(wall.start, wall.end)


@dataclass(frozen=True)
class Totals:
    count: int
    length: float
    face_area: float  # one side of the walls, openings taken out
    volume: float
    doors: int
    windows: int


def totals(walls, openings=()) -> Totals:
    """Measured along centre lines, so corners are not trimmed."""
    walls = {w.id: w for w in walls}
    openings = list(openings)
    return Totals(
        len(walls),
        sum(length(w) for w in walls.values()),
        sum(length(w) * w.height for w in walls.values())
        - sum(o.width * o.height for o in openings),
        sum(length(w) * w.height * w.thickness for w in walls.values())
        - sum(o.width * o.height * walls[o.wall_id].thickness for o in openings),
        sum(o.kind == "door" for o in openings),
        sum(o.kind == "window" for o in openings),
    )
