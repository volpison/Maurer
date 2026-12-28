# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for levels (floors of the building)."""

from dataclasses import replace

from maurer.core.model import Level, Project
from maurer.core.slabs import THICKNESS

STOREY = 2.8  # assumed wall height below a new level when the top level has no walls


def ordered(project: Project) -> list[Level]:
    """From the lowest to the highest."""
    return sorted(project.levels.values(), key=lambda level: (level.elevation, level.id))


def below(project: Project, level_id: int) -> Level | None:
    found = ordered(project)
    index = [level.id for level in found].index(level_id)
    return found[index - 1] if index else None


def add(project: Project) -> Level:
    """A new level on top: above the tallest wall of the highest one, plus a slab."""
    top = ordered(project)[-1]
    height = max((w.height for w in project.walls.values() if w.level_id == top.id),
                 default=STOREY)
    taken = {level.name for level in project.levels.values()}
    number = len(project.levels) + 1
    while f"Level {number}" in taken:
        number += 1
    level = Level(project.next_id, f"Level {number}",
                  round(top.elevation + height + THICKNESS, 3))
    project.levels[level.id] = level
    project.next_id += 1
    return level


def remove_problem(project: Project, level_id: int) -> str | None:
    if len(project.levels) == 1:
        return "A building needs at least one level."
    elements = [*project.walls.values(), *project.slabs.values()]
    if any(e.level_id == level_id for e in elements):
        return "This level is not empty. Delete its walls and slabs first."
    return None


def remove(project: Project, level_id: int) -> None:
    del project.levels[level_id]
    for name in [n for n in project.room_names.values() if n.level_id == level_id]:
        del project.room_names[name.id]


def set_elevation(project: Project, level_id: int, elevation: float) -> None:
    project.levels[level_id] = replace(project.levels[level_id], elevation=elevation)
