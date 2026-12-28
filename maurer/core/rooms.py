# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rooms: the spaces that the walls of one level close off.

Worked out from the walls each time and never saved. The centre lines form a
network; each closed face of it is a room, measured to the faces of its walls.
"""

from dataclasses import dataclass
from itertools import pairwise
from math import atan2, dist, floor, hypot

TOLERANCE = 1e-4  # metres: points this close are the same point
MIN_AREA = 0.1  # square metres: smaller gaps between walls are not rooms


@dataclass(frozen=True)
class Room:
    outline: tuple  # inside faces of the surrounding walls, anticlockwise
    holes: tuple  # outlines of free-standing walls inside the room
    area: float
    perimeter: float
    label: tuple  # a point inside the room, to write its area at


def find(walls) -> list[Room]:
    """The rooms closed by these walls, which must all be on the same level."""
    points, edges = _network(list(walls))
    cycles = _cycles(points, edges)
    # A wall with the same face on both sides closes nothing off.
    bridges = {frozenset((a, b)) for steps in (set(_steps(cycle)) for cycle in cycles)
               for a, b in steps if (b, a) in steps}
    if bridges:
        edges = {key: value for key, value in edges.items() if key not in bridges}
        cycles = _cycles(points, edges)
    part = _parts(edges)

    faces, outsides = [], []
    for cycle in cycles:
        centre = [points[node] for node in cycle]
        halves = [edges[frozenset(step)] / 2 for step in _steps(cycle)]
        inner = _inset(centre, halves)
        (faces if _area(centre) > 0 else outsides).append((part[cycle[0]], halves, centre, inner))

    holes = [[] for _ in faces]
    for group, _halves, centre, inner in outsides:
        around = [(_area(face[2]), i) for i, face in enumerate(faces)
                  if face[0] != group and _inside(centre[0], [face[2]])]
        if around:
            holes[min(around)[1]].append(inner)

    rooms = []
    for (_group, halves, centre, inner), inside in zip(faces, holes, strict=True):
        area = _area(inner) + sum(_area(hole) for hole in inside)  # holes are clockwise
        if area < MIN_AREA or not _keeps_direction(centre, inner) or not _clear(inner, centre, halves):
            continue
        rings = [inner, *inside]
        rooms.append(Room(
            tuple(inner), tuple(tuple(hole) for hole in inside), area,
            sum(dist(a, b) for ring in rings for a, b in _steps(ring)), _label(rings)))
    return rooms


def _steps(ring):
    return [(ring[i], ring[(i + 1) % len(ring)]) for i in range(len(ring))]


def _network(walls):
    """Points, and the thickness of each stretch of wall between two of them."""
    points, cells = [], {}

    def node(point):
        x, y = (floor(v / TOLERANCE) for v in point)
        for i in (x - 1, x, x + 1):
            for j in (y - 1, y, y + 1):
                for found in cells.get((i, j), ()):
                    if dist(points[found], point) <= TOLERANCE:
                        return found
        points.append(point)
        cells.setdefault((x, y), []).append(len(points) - 1)
        return len(points) - 1

    cuts = [[(0.0, wall.start), (1.0, wall.end)] for wall in walls]
    boxes = [(min(w.start[0], w.end[0]) - TOLERANCE, min(w.start[1], w.end[1]) - TOLERANCE,
              max(w.start[0], w.end[0]) + TOLERANCE, max(w.start[1], w.end[1]) + TOLERANCE)
             for w in walls]
    for i, first in enumerate(walls):
        for j in range(i + 1, len(walls)):
            a, b = boxes[i], boxes[j]
            if a[0] > b[2] or b[0] > a[2] or a[1] > b[3] or b[1] > a[3]:
                continue
            second = walls[j]
            for wall, other, at in ((first, second, i), (second, first, j)):
                for end in (other.start, other.end):
                    share = _along(end, wall)
                    if share is not None:
                        cuts[at].append((share, end))
            crossing = _crossing(first, second)
            if crossing:
                cuts[i].append((crossing[0], crossing[2]))
                cuts[j].append((crossing[1], crossing[2]))

    edges = {}
    for wall, found in zip(walls, cuts, strict=True):
        chain = [node(point) for _, point in sorted(found)]
        for a, b in pairwise(chain):
            if a != b:
                key = frozenset((a, b))
                edges[key] = max(edges.get(key, 0.0), wall.thickness)
    return points, edges


def _along(point, wall):
    """How far along the wall (0 to 1) the point lies, or None when it is not on it."""
    (ax, ay), (bx, by) = wall.start, wall.end
    dx, dy = bx - ax, by - ay
    long = dx * dx + dy * dy
    if long < TOLERANCE * TOLERANCE:  # only a hand-edited file has walls this short
        return None
    share = ((point[0] - ax) * dx + (point[1] - ay) * dy) / long
    if not 0 < share < 1 or dist(point, (ax + share * dx, ay + share * dy)) > TOLERANCE:
        return None
    return share


def _crossing(first, second):
    """(share of first, share of second, point) where two walls cross, or None."""
    (ax, ay), (bx, by) = first.start, first.end
    (cx, cy), (ex, ey) = second.start, second.end
    turn = (bx - ax) * (ey - cy) - (by - ay) * (ex - cx)
    if abs(turn) < 1e-9:
        return None
    t = ((cx - ax) * (ey - cy) - (cy - ay) * (ex - cx)) / turn
    u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / turn
    if not (0 < t < 1 and 0 < u < 1):
        return None
    return t, u, (ax + t * (bx - ax), ay + t * (by - ay))


def _cycles(points, edges):
    """Walk every face, keeping it on the left."""
    near = {}
    for key in edges:
        a, b = key
        near.setdefault(a, []).append(b)
        near.setdefault(b, []).append(a)
    for node, others in near.items():
        others.sort(key=lambda other: atan2(points[other][1] - points[node][1],
                                            points[other][0] - points[node][0]))
    cycles, walked = [], set()
    for start in [(a, b) for a, others in near.items() for b in others]:
        cycle, step = [], start
        while step not in walked:
            walked.add(step)
            cycle.append(step[0])
            here, there = step
            step = (there, near[there][near[there].index(here) - 1])
        if cycle:
            cycles.append(cycle)
    return cycles


def _parts(edges):
    """For each point, a number shared by all points joined to it."""
    parent = {}

    def root(node):
        while parent.setdefault(node, node) != node:
            parent[node] = node = parent[parent[node]]
        return node

    for a, b in edges:
        parent[root(a)] = root(b)
    return {node: root(node) for node in list(parent)}


def _inset(ring, halves):
    """Move each side of the ring to its left by half its wall's thickness."""
    lines = []
    for (a, b), half in zip(_steps(ring), halves, strict=True):
        long = dist(a, b)
        dx, dy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
        lines.append(((a[0] - dy * half, a[1] + dx * half),
                      (b[0] - dy * half, b[1] + dx * half), (dx, dy)))
    corners = []
    for before, after in zip(lines[-1:] + lines[:-1], lines, strict=True):
        (p, end, d), (q, _, e) = before, after
        turn = d[0] * e[1] - d[1] * e[0]
        if abs(turn) < 1e-6:  # in line: a step where the thickness changes
            corners += [end] if dist(end, q) <= TOLERANCE else [end, q]
        else:
            t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / turn
            corners.append((p[0] + d[0] * t, p[1] + d[1] * t))
    return corners


def _keeps_direction(centre, inner) -> bool:
    """False when the walls are so thick that the inside has turned itself inside out."""
    def spread(ring):
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        return max(xs) - min(xs), max(ys) - min(ys)

    return all(small <= big + TOLERANCE for small, big in
               zip(spread(inner), spread(centre), strict=True)) and _inside(_label([inner]), [centre])


def _clear(inner, centre, halves) -> bool:
    """False when a spot meant to be floor is inside a wall: opposite walls have overlapped."""
    x, y = _label([inner])
    for (a, b), half in zip(_steps(centre), halves, strict=True):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = hypot(dx, dy)
        along = ((x - a[0]) * dx + (y - a[1]) * dy) / length
        if 0 <= along <= length and abs(dx * (y - a[1]) - dy * (x - a[0])) / length < half - TOLERANCE:
            return False
    return True


def contains(room: Room, point) -> bool:
    """True when the point is on the floor of the room."""
    return _inside(point, [room.outline, *room.holes])


def fits(room: Room, width: float, height: float) -> bool:
    """True when a box this size, centred on the label, is all floor."""
    x, y = room.label
    low, high = (x - width / 2, y - height / 2), (x + width / 2, y + height / 2)
    # The label is on the floor, so the box is too unless a wall face runs through it.
    return not any(_enters(a, b, low, high)
                   for ring in (room.outline, *room.holes) for a, b in _steps(ring))


def _enters(a, b, low, high) -> bool:
    """True when the segment from a to b passes through the inside of the box."""
    first, last = 0.0, 1.0  # the part of the segment still inside, as shares of it
    for axis in (0, 1):
        step = b[axis] - a[axis]
        if step == 0:
            if not low[axis] < a[axis] < high[axis]:
                return False
            continue
        near, far = sorted(((low[axis] - a[axis]) / step, (high[axis] - a[axis]) / step))
        first, last = max(first, near), min(last, far)
    return first < last


def _area(ring) -> float:
    """Positive when anticlockwise."""
    ox, oy = ring[0]  # measured from a corner, to stay exact far from the origin
    return sum((a[0] - ox) * (b[1] - oy) - (b[0] - ox) * (a[1] - oy)
               for a, b in _steps(ring)) / 2


def _crossings(y, rings):
    return sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                  for ring in rings for a, b in _steps(ring) if (a[1] > y) != (b[1] > y))


def _inside(point, rings) -> bool:
    return sum(x > point[0] for x in _crossings(point[1], rings)) % 2 == 1


def _label(rings):
    """The middle of the widest stretch of floor on a few lines across the room."""
    ys = [p[1] for p in rings[0]]
    low, high = min(ys), max(ys)
    best = (-1.0, rings[0][0])
    for share in (0.5, 0.3, 0.7, 0.15, 0.85):
        y = low + (high - low) * share
        found = _crossings(y, rings)
        for left, right in zip(found[::2], found[1::2], strict=False):
            if right - left > best[0] + TOLERANCE:
                best = (right - left, ((left + right) / 2, y))
    return best[1]
