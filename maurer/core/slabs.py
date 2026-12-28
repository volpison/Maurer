# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for floors and roofs: flat slabs with any outline whose sides do not cross."""

from dataclasses import dataclass, replace
from itertools import combinations
from math import dist

from maurer.core.model import Point, Project, Slab

MIN_SIDE = 0.05
THICKNESS = 0.15
_TOUCH = 1e-6  # metres: sides this close to each other touch

Outline = tuple[Point, ...]


def rectangle(start: Point, end: Point) -> Outline:
    """The outline of the rectangle with these opposite corners."""
    (x0, y0), (x1, y1) = start, end
    return (x0, y0), (x1, y0), (x1, y1), (x0, y1)


def _away(point, a, b) -> float:
    """Distance from a point to the segment from a to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    long = dx * dx + dy * dy
    share = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / long if long else 0
    share = min(1, max(0, share))
    return dist(point, (a[0] + share * dx, a[1] + share * dy))


def _turn(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _meet(a, b, c, d) -> bool:
    """True when the segments cross or touch."""
    if _turn(a, b, c) * _turn(a, b, d) < 0 and _turn(c, d, a) * _turn(c, d, b) < 0:
        return True
    return min(_away(a, c, d), _away(b, c, d), _away(c, a, b), _away(d, a, b)) <= _TOUCH


def problem(corners, closed: bool = True) -> str | None:
    """Why these corners cannot be a slab, or with closed=False, the start of one."""
    count = len(corners)
    if closed and count < 3:
        return "A slab needs at least three corners."
    sides_ = [(corners[i], corners[(i + 1) % count])
              for i in range(count if closed else count - 1)]
    if any(dist(a, b) < MIN_SIDE for a, b in sides_):
        return "Two corners are too close together."
    for (i, (a, b)), (j, (c, d)) in combinations(enumerate(sides_), 2):
        if j == i + 1:  # neighbours share b == c; they must not fold back
            bad = _away(d, a, b) <= _TOUCH or _away(a, c, d) <= _TOUCH
        elif closed and i == 0 and j == count - 1:  # here d == a
            bad = _away(c, a, b) <= _TOUCH or _away(b, c, d) <= _TOUCH
        else:
            bad = _meet(a, b, c, d)
        if bad:
            return "The sides of a slab must not cross or touch."
    return None


def area(slab: Slab) -> float:
    ox, oy = slab.outline[0]  # measured from a corner, to stay exact far from the origin
    ring = slab.outline
    return abs(sum((a[0] - ox) * (b[1] - oy) - (b[0] - ox) * (a[1] - oy)
                   for a, b in zip(ring, ring[1:] + ring[:1], strict=True))) / 2


def possible(slab: Slab) -> bool:
    return slab.thickness > 0 and problem(slab.outline) is None


def add(project: Project, level_id: int, outline, thickness: float = THICKNESS) -> Slab | None:
    """Add a slab and return it; return None when the outline cannot be one."""
    slab = Slab(project.next_id, level_id, tuple(outline), thickness)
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
