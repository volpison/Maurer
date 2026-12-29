# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""What is left of a flat shape after others are taken out of it, and where to sample it.

A shape is a list of rings (outlines and holes) read by the even-odd rule, in metres.
"""

from itertools import combinations, pairwise
from math import ceil

import numpy as np

_TINY = 1e-6  # metres; thinner slivers are only rounding


def within(point, rings) -> bool:
    """Whether the point is inside the shape."""
    x, y = point
    inside = False
    for ring in rings:
        for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
            if (a[1] > y) != (b[1] > y) and x < a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]):
                inside = not inside
    return inside


def left(shape, cuts) -> list:
    """The parts of shape outside every one of cuts, as upright trapezoids.

    Each is (x0, x1, (bottom at x0, bottom at x1), (top at x0, top at x1)).
    """
    sides = [(a, b) for rings in (shape, *cuts) for ring in rings
             for a, b in zip(ring, ring[1:] + ring[:1], strict=True)]
    stops = {p[0] for side in sides for p in side}
    stops.update(x for one, two in combinations(sides, 2) if (x := _crossing(one, two)) is not None)
    stops = sorted(stops)
    found = []
    for x0, x1 in pairwise(stops):
        if x1 - x0 < _TINY:
            continue
        mid = (x0 + x1) / 2
        # No two sides cross between x0 and x1, so their order up the strip holds all along it.
        across = sorted((side for side in sides
                         if min(side[0][0], side[1][0]) <= x0 + _TINY
                         and max(side[0][0], side[1][0]) >= x1 - _TINY),
                        key=lambda side: _height(side, mid))
        run = None  # the sides under and over the part being gathered
        for under, over in pairwise(across):
            low, high = _height(under, mid), _height(over, mid)
            if high - low < _TINY:
                continue
            spot = (mid, (low + high) / 2)
            if within(spot, shape) and not any(within(spot, cut) for cut in cuts):
                if run and abs(_height(run[1], mid) - low) < _TINY:
                    run = (run[0], over)
                    continue
                if run:
                    found.append(_trapezoid(x0, x1, run))
                run = (under, over)
        if run:
            found.append(_trapezoid(x0, x1, run))
    return found


def samples(parts: list, width: float, height: float, across: int) -> tuple:
    """Points spread over the parts and the area each stands for: two arrays.

    A width by height rectangle gets about across by across points, and every part, however
    narrow, gets at least one.
    """
    points, areas = [], []
    for x0, x1, bottom, top in parts:
        tall = max(top[0] - bottom[0], top[1] - bottom[1])
        columns = max(1, ceil(across * (x1 - x0) / width - _TINY))
        rows = max(1, ceil(across * tall / height - _TINY))
        for i in range(columns):
            at = (i + 0.5) / columns
            low = bottom[0] + (bottom[1] - bottom[0]) * at
            high = top[0] + (top[1] - top[0]) * at
            for j in range(rows):
                points.append((x0 + (x1 - x0) * at, low + (high - low) * (j + 0.5) / rows))
                areas.append((x1 - x0) / columns * (high - low) / rows)
    return np.array(points), np.array(areas)


def _trapezoid(x0, x1, run) -> tuple:
    under, over = run
    return (x0, x1, (_height(under, x0), _height(under, x1)),
            (_height(over, x0), _height(over, x1)))


def _height(side, x: float) -> float:
    a, b = side
    return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])


def _crossing(one, two) -> float | None:
    """The x where the two sides cross, or None."""
    (p, q), (r, s) = one, two
    d, e = (q[0] - p[0], q[1] - p[1]), (s[0] - r[0], s[1] - r[1])
    turn = d[0] * e[1] - d[1] * e[0]
    if abs(turn) < 1e-12:
        return None
    off = (r[0] - p[0], r[1] - p[1])
    t = (off[0] * e[1] - off[1] * e[0]) / turn
    u = (off[0] * d[1] - off[1] * d[0]) / turn
    return p[0] + d[0] * t if 0 <= t <= 1 and 0 <= u <= 1 else None
