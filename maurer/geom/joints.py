# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The plan outline of each wall where walls meet.

Walls that share an end are mitred. A wall that ends on the middle of another
one stops at its face. Walls that merely cross are left as they are.

A cut never reaches half way along a wall, so that a short wall keeps a shape
that can be drawn and selected. Where it would, that end is left as it was.
"""

import numpy as np

from maurer.core.model import Project, Wall

_SAME = 1e-6
_SPIKE = 4.0  # a corner further out than this many half thicknesses is left square


def _cross(a, b) -> float:
    return float(a[0] * b[1] - a[1] * b[0])


def _left(direction) -> np.ndarray:
    return np.array([-direction[1], direction[0]])


def _meet(p, d, q, e) -> np.ndarray | None:
    """Where the line p + t*d meets the line q + s*e, or None when parallel."""
    turn = _cross(d, e)
    return None if abs(turn) < _SAME else p + d * (_cross(q - p, e) / turn)


def clip(polygon: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """The part of a polygon where distance (one value per corner) is not negative."""
    kept = []
    for i, point in enumerate(polygon):
        j = (i + 1) % len(polygon)
        if distance[i] >= 0:
            kept.append(point)
        if (distance[i] >= 0) != (distance[j] >= 0):
            share = distance[i] / (distance[i] - distance[j])
            kept.append(point + (polygon[j] - point) * share)
    return np.array(kept).reshape(-1, 2)


class _End:
    """One end of a wall, seen from that end looking along the wall."""

    def room_for(self, corner) -> bool:
        """Whether cutting back to this corner leaves more than the far half of the wall."""
        return float(np.dot(corner - self.point, self.away)) < self.length / 2 - _SAME

    def __init__(self, wall: Wall, at_start: bool):
        here, there = (wall.start, wall.end) if at_start else (wall.end, wall.start)
        self.wall, self.at_start = wall, at_start
        self.point = np.array(here, float)
        along = np.array(there, float) - self.point
        self.length = float(np.linalg.norm(along))
        self.away = along / self.length
        self.half = wall.thickness / 2
        side = _left(self.away) * self.half
        self.left, self.right = self.point + side, self.point - side
        self.node = False  # whether the outline passes through the shared point


def _mitre(group: list[_End]) -> None:
    group.sort(key=lambda end: np.arctan2(end.away[1], end.away[0]))
    for first, second in zip(group, group[1:] + group[:1], strict=True):
        corner = _meet(first.left, first.away, second.right, second.away)
        limit = _SPIKE * max(first.half, second.half)
        if (corner is not None and np.linalg.norm(corner - first.point) <= limit
                and first.room_for(corner) and second.room_for(corner)):
            first.left = second.right = corner
    for end in group:
        end.node = len(group) > 2


class _Hosts:
    """The centre lines of all walls as arrays, to search them all at once."""

    def __init__(self, walls):
        self.walls = walls
        self.level = np.array([w.level_id for w in walls])
        self.start = np.array([w.start for w in walls], float).reshape(-1, 2)
        line = np.array([w.end for w in walls], float).reshape(-1, 2) - self.start
        self.size = np.linalg.norm(line, axis=1)
        self.along = line / self.size[:, None]

    def under(self, end: _End) -> np.ndarray:
        """Indices of the walls on whose middle this end lies."""
        offset = end.point - self.start
        reach = (offset * self.along).sum(axis=1)
        aside = self.along[:, 0] * offset[:, 1] - self.along[:, 1] * offset[:, 0]
        return np.flatnonzero((self.level == end.wall.level_id) & (reach > _SAME)
                              & (reach < self.size - _SAME) & (np.abs(aside) <= _SAME))


def _faces(end: _End, hosts: _Hosts) -> list[tuple[np.ndarray, np.ndarray]]:
    """The faces (point, outward normal) that this end has to stop at."""
    found = []
    for i in hosts.under(end):
        other, along = hosts.walls[i], hosts.along[i]
        lean = float(np.dot(_left(along), end.away))
        if other.id == end.wall.id or abs(lean) < _SAME:  # running along the other wall
            continue
        normal = _left(along) * np.sign(lean)
        face = end.point + normal * other.thickness / 2
        side = _left(end.away) * end.half
        cuts = [_meet(end.point + offset, end.away, face, along) for offset in (side, -side)]
        if all(cut is not None and end.room_for(cut) for cut in cuts):
            found.append((face, normal))
    return found


def outlines(project: Project) -> dict[int, np.ndarray]:
    """Counter-clockwise plan polygons, shape (corners, 2), by wall ID."""
    walls = list(project.walls.values())
    ends = {(w.id, at_start): _End(w, at_start) for w in walls for at_start in (True, False)}
    groups: dict[tuple, list[_End]] = {}
    for end in ends.values():
        key = (end.wall.level_id, *np.round(end.point / _SAME).astype(np.int64))
        groups.setdefault(key, []).append(end)
    for group in groups.values():
        if len(group) > 1:
            _mitre(group)

    hosts = _Hosts(walls)
    result = {}
    for wall in walls:
        start, end = ends[wall.id, True], ends[wall.id, False]
        # Seen from the far end, left and right swap over.
        points = [start.right, end.left]
        points += [end.point] if end.node else []
        points += [end.right, start.left]
        points += [start.point] if start.node else []
        polygon = np.array(points)
        # Cut after mitring, so that several walls may end on the same spot.
        for each in (start, end):
            for face, normal in _faces(each, hosts):
                polygon = clip(polygon, (polygon - face) @ normal)
        result[wall.id] = polygon
    return result
