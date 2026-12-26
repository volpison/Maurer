# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for doors and windows: where they fit, adding and changing them."""

from dataclasses import replace
from math import dist

from maurer.core.model import Opening, Point, Project, Wall
from maurer.core.walls import length

DEFAULTS = {"door": {"width": 0.9, "height": 2.1, "sill": 0.0},
            "window": {"width": 1.2, "height": 1.2, "sill": 0.9}}
STEP = 0.05
_SLACK = 1e-9  # rounding room, so that an exact fit is accepted


def in_wall(project: Project, wall_id: int) -> list[Opening]:
    """The openings of one wall, from its start to its end."""
    found = (o for o in project.openings.values() if o.wall_id == wall_id)
    return sorted(found, key=lambda o: o.offset)


def problem(wall: Wall, opening: Opening, others) -> str | None:
    """Why the opening cannot be in this wall, in words for the user; None if it can."""
    if opening.kind not in DEFAULTS or min(opening.width, opening.height) <= 0 or opening.sill < 0:
        return "That size is not possible."
    left, right = opening.offset - opening.width / 2, opening.offset + opening.width / 2
    if left < -_SLACK or right > length(wall) + _SLACK:
        return "It is too wide for this place in the wall."
    if opening.sill + opening.height > wall.height + _SLACK:
        return "It is taller than the wall allows."
    for other in others:
        if other.id != opening.id and abs(other.offset - opening.offset) < (
                other.width + opening.width) / 2 - _SLACK:
            return "It would overlap another door or window."
    return None


def offset_at(wall: Wall, point: Point, width: float) -> float:
    """The offset nearest to a clicked point, kept inside the wall where possible."""
    size = length(wall)
    along = sum((point[i] - wall.start[i]) * (wall.end[i] - wall.start[i]) for i in (0, 1)) / size
    snapped = round(along / STEP) * STEP
    return min(max(snapped, width / 2), max(size - width / 2, width / 2))


def centre(wall: Wall, offset: float) -> Point:
    share = offset / dist(wall.start, wall.end)
    return tuple(wall.start[i] + (wall.end[i] - wall.start[i]) * share for i in (0, 1))


def draft(project: Project, wall_id: int, kind: str, offset: float, **size) -> Opening:
    """An opening that is not in the project yet."""
    return Opening(project.next_id, wall_id, kind, offset, **(DEFAULTS[kind] | size))


def add(project: Project, opening: Opening) -> str | None:
    """Add a draft; return the reason when it does not fit."""
    reason = problem(project.walls[opening.wall_id], opening, in_wall(project, opening.wall_id))
    if reason is None:
        project.openings[opening.id] = opening
        project.next_id = max(project.next_id, opening.id + 1)
    return reason


def change_problem(project: Project, opening_id: int, **changes) -> str | None:
    changed = replace(project.openings[opening_id], **changes)
    return problem(project.walls[changed.wall_id], changed, in_wall(project, changed.wall_id))


def change(project: Project, opening_id: int, **changes) -> None:
    project.openings[opening_id] = replace(project.openings[opening_id], **changes)


def wall_change_problem(project: Project, wall_id: int, **changes) -> str | None:
    """Is the changed wall possible, and would its doors and windows still fit?"""
    changed = replace(project.walls[wall_id], **changes)
    if min(changed.thickness, changed.height) <= 0:
        return "That size is not possible."
    openings = in_wall(project, wall_id)
    if any(problem(changed, o, openings) for o in openings):
        return "A door or window would no longer fit. Change or delete it first."
    return None
