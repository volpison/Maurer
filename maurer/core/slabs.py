# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for rectangular floors and roofs."""

from dataclasses import dataclass, replace

from maurer.core.model import Point, Project, Slab

MIN_SIDE = 0.05
THICKNESS = 0.15


def sides(slab: Slab) -> tuple[float, float]:
    return abs(slab.end[0] - slab.start[0]), abs(slab.end[1] - slab.start[1])


def area(slab: Slab) -> float:
    width, depth = sides(slab)
    return width * depth


def possible(slab: Slab) -> bool:
    return min(sides(slab)) >= MIN_SIDE and slab.thickness > 0


def add(project: Project, level_id: int, start: Point, end: Point,
        thickness: float = THICKNESS) -> Slab | None:
    """Add a slab and return it; return None when it is too narrow."""
    slab = Slab(project.next_id, level_id, start, end, thickness)
    if level_id not in project.levels or not possible(slab):
        return None
    project.slabs[slab.id] = slab
    project.next_id += 1
    return slab


def change(project: Project, slab_id: int, **changes) -> None:
    project.slabs[slab_id] = replace(project.slabs[slab_id], **changes)


@dataclass(frozen=True)
class Totals:
    count: int
    area: float  # overlapping slabs are counted twice
    volume: float


def totals(slabs) -> Totals:
    slabs = list(slabs)
    return Totals(len(slabs), sum(area(s) for s in slabs),
                  sum(area(s) * s.thickness for s in slabs))
