# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The plan outline of each wall where walls meet.

Walls that share an end are mitred. A wall that ends on the middle of another
one stops at its face. Walls that merely cross are left as they are.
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


class _End:
    """One end of a wall, seen from that end looking along the wall."""

    def __init__(self, wall: Wall, at_start: bool):
        here, there = (wall.start, wall.end) if at_start else (wall.end, wall.start)
        self.wall, self.at_start = wall, at_start
        self.point = np.array(here, float)
        along = np.array(there, float) - self.point
        self.away = along / np.linalg.norm(along)
        self.half = wall.thickness / 2
        side = _left(self.away) * self.half
        self.left, self.right = self.point + side, self.point - side
        self.node = False  # whether the outline passes through the shared point


def _mitre(group: list[_End]) -> None:
    group.sort(key=lambda end: np.arctan2(end.away[1], end.away[0]))
    for first, second in zip(group, group[1:] + group[:1], strict=True):
        corner = _meet(first.left, first.away, second.right, second.away)
        limit = _SPIKE * max(first.half, second.half)
        if corner is not None and np.linalg.norm(corner - first.point) <= limit:
            first.left = second.right = corner
    for end in group:
        end.node = len(group) > 2


def _stop_at_face(end: _End, walls) -> None:
    """Shorten a wall that ends on the middle of another, up to that wall's face."""
    for other in walls:
        if other.id == end.wall.id or other.level_id != end.wall.level_id:
            continue
        start, stop = np.array(other.start, float), np.array(other.end, float)
        size = np.linalg.norm(stop - start)
        along = (stop - start) / size
        reach = float(np.dot(end.point - start, along))
        if not (_SAME < reach < size - _SAME) or abs(_cross(along, end.point - start)) > _SAME:
            continue
        toward = 1.0 if np.dot(_left(along), end.away) > 0 else -1.0
        face = start + _left(along) * toward * other.thickness / 2
        left = _meet(end.left, end.away, face, along)
        right = _meet(end.right, end.away, face, along)
        limit = _SPIKE * max(end.half, other.thickness / 2)
        if (left is not None and right is not None
                and max(np.linalg.norm(left - end.point),
                        np.linalg.norm(right - end.point)) <= limit):
            end.left, end.right = left, right
            return


def outlines(project: Project) -> dict[int, np.ndarray]:
    """Counter-clockwise plan polygons, shape (4 to 6, 2), by wall ID."""
    walls = list(project.walls.values())
    ends = {(w.id, at_start): _End(w, at_start) for w in walls for at_start in (True, False)}
    groups: dict[tuple, list[_End]] = {}
    for end in ends.values():
        key = (end.wall.level_id, *np.round(end.point / _SAME).astype(np.int64))
        groups.setdefault(key, []).append(end)
    for group in groups.values():
        if len(group) > 1:
            _mitre(group)
        else:
            _stop_at_face(group[0], walls)

    result = {}
    for wall in walls:
        start, end = ends[wall.id, True], ends[wall.id, False]
        # Seen from the far end, left and right swap over.
        points = [start.right, end.left]
        points += [end.point] if end.node else []
        points += [end.right, start.left]
        points += [start.point] if start.node else []
        result[wall.id] = np.array(points)
    return result
