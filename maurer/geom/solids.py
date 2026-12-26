# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Walls, with their openings, as solids. Plan (x, y) maps to 3D (x, y) with z pointing up."""

from dataclasses import replace

import numpy as np

from maurer.core.model import Project, Wall
from maurer.core.openings import in_wall
from maurer.core.walls import length

# Corners 0-3 are the footprint (counter-clockwise), 4-7 the same at the top.
_FACES = ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
_TRIANGLES = np.array([[f[i] for i in (0, 1, 2, 0, 2, 3)] for f in _FACES]).ravel()


def footprint(wall: Wall) -> np.ndarray:
    """The four plan corners of a wall, counter-clockwise, shape (4, 2)."""
    start, end = np.array(wall.start), np.array(wall.end)
    along = (end - start) / np.linalg.norm(end - start)
    side = np.array([-along[1], along[0]]) * wall.thickness / 2
    return np.array([start - side, end - side, end + side, start + side])


def span(wall: Wall, left: float, right: float) -> Wall:
    """The piece of a wall between two distances from its start."""
    start, end = np.array(wall.start, float), np.array(wall.end, float)
    step = (end - start) / length(wall)
    return replace(wall, start=tuple(start + step * left), end=tuple(start + step * right))


def _box(wall: Wall, bottom: float, top: float) -> np.ndarray:
    base = footprint(wall)
    corners = np.vstack([np.column_stack([base, np.full(4, z)]) for z in (bottom, top)])
    points = corners[_TRIANGLES]
    a, b, c = points[0::3], points[1::3], points[2::3]
    normals = np.cross(b - a, c - a)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    return np.hstack([points, np.repeat(normals, 3, axis=0)])


def wall_mesh(wall: Wall, elevation: float, openings=()) -> np.ndarray:
    """Rows of x, y, z, nx, ny, nz. The wall is built as boxes around its openings.

    The openings must fit the wall and be ordered from its start.
    """
    pieces = []  # (left, right, bottom, top)
    done = 0.0
    for o in openings:
        left, right = o.offset - o.width / 2, o.offset + o.width / 2
        pieces += [(done, left, 0.0, wall.height), (left, right, 0.0, o.sill),
                   (left, right, o.sill + o.height, wall.height)]
        done = right
    pieces.append((done, length(wall), 0.0, wall.height))
    return np.vstack([
        _box(span(wall, left, right), elevation + bottom, elevation + top)
        for left, right, bottom, top in pieces
        if right - left > 1e-6 and top - bottom > 1e-6
    ] or [np.empty((0, 6))])


def project_mesh(project: Project) -> np.ndarray:
    meshes = [wall_mesh(w, project.levels[w.level_id].elevation, in_wall(project, w.id))
              for w in project.walls.values()]
    return np.vstack(meshes).astype(np.float32) if meshes else np.empty((0, 6), np.float32)
