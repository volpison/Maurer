# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Walls, with their openings, as solids. Plan (x, y) maps to 3D (x, y) with z pointing up."""

from dataclasses import replace

import numpy as np

from maurer.core.model import Project, Slab, Wall
from maurer.core.openings import in_wall
from maurer.core.walls import length
from maurer.geom.joints import clip, outlines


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


def _area(polygon: np.ndarray) -> float:
    if len(polygon) < 3:
        return 0.0
    x, y = (polygon - polygon[0]).T
    return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2


def _turn(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _lobes(points: list) -> list[list]:
    """Split a polygon wherever a corner touches one of its edges from inside."""
    count = len(points)
    for i in range(count):
        ring = points[i:] + points[:i]
        here = ring[0]
        for k in range(1, count - 1):
            a, b = ring[k], ring[k + 1]
            between = float(np.dot(here - a, here - b)) < -1e-12
            if between and abs(_turn(a, b, here)) < 1e-12:
                return _lobes(ring[:k + 1]) + _lobes([here, *ring[k + 1:]])
    return [points]


def _triangles(polygon: np.ndarray) -> list:
    """Cut a counter-clockwise polygon, convex or not, into triangles (ear clipping)."""
    found = []
    for left in _lobes(list(polygon)):
        while len(left) >= 3:
            for i in range(len(left)):
                a, b, c = left[i - 1], left[i], left[(i + 1) % len(left)]
                if abs(_turn(a, b, c)) < 1e-12:  # a straight or repeated corner
                    del left[i]
                    break
                # A corner on the new edge blocks the ear as much as one inside it.
                others = (p for p in left
                          if not any(np.allclose(p, q, atol=1e-9, rtol=0) for q in (a, b, c)))
                if _turn(a, b, c) > 0 and not any(
                        min(_turn(a, b, p), _turn(b, c, p), _turn(c, a, p)) > -1e-12
                        for p in others):
                    found.append((a, b, c))
                    del left[i]
                    break
            else:
                break
    return found


def _prism(polygon: np.ndarray, bottom: float, top: float) -> np.ndarray:
    """A solid with this plan outline, as rows of x, y, z, nx, ny, nz."""
    rows = []

    def add(points, normal):
        rows.extend([*p, *normal] for p in points)

    for a, b, c in _triangles(polygon):
        add([(*a, top), (*b, top), (*c, top)], (0, 0, 1))
        add([(*a, bottom), (*c, bottom), (*b, bottom)], (0, 0, -1))
    for a, b in zip(polygon, np.roll(polygon, -1, axis=0), strict=True):
        size = np.linalg.norm(b - a)
        if size < 1e-9:
            continue
        normal = ((b[1] - a[1]) / size, (a[0] - b[0]) / size, 0)
        add([(*a, bottom), (*b, bottom), (*b, top)], normal)
        add([(*a, bottom), (*b, top), (*a, top)], normal)
    return np.array(rows, float).reshape(-1, 6)


def wall_mesh(wall: Wall, elevation: float, openings=(), outline=None) -> np.ndarray:
    """Rows of x, y, z, nx, ny, nz. The wall is built as pieces around its openings.

    The openings must fit the wall and be ordered from its start. The outline is
    the wall's plan shape after joining; without it the wall has square ends.
    """
    outline = footprint(wall) if outline is None else outline
    pieces = []  # (left, right, bottom, top); None reaches to the end of the outline
    done = None
    for o in openings:
        left, right = o.offset - o.width / 2, o.offset + o.width / 2
        pieces += [(done, left, 0.0, wall.height), (left, right, 0.0, o.sill),
                   (left, right, o.sill + o.height, wall.height)]
        done = right
    pieces.append((done, None, 0.0, wall.height))

    start = np.array(wall.start, float)
    step = (np.array(wall.end, float) - start) / length(wall)
    meshes = []
    for left, right, bottom, top in pieces:
        polygon = outline
        if left is not None:
            polygon = clip(polygon, (polygon - start) @ step - left)
        if right is not None and len(polygon):
            polygon = clip(polygon, right - (polygon - start) @ step)
        if _area(polygon) > 1e-9 and top - bottom > 1e-6:
            meshes.append(_prism(polygon, elevation + bottom, elevation + top))
    return np.vstack(meshes or [np.empty((0, 6))])


def slab_mesh(slab: Slab, elevation: float) -> np.ndarray:
    (x0, x1), (y0, y1) = (sorted(pair) for pair in zip(slab.start, slab.end, strict=True))
    outline = np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], float)
    return _prism(outline, elevation - slab.thickness, elevation)


def project_mesh(project: Project, top: float | None = None) -> np.ndarray:
    """Everything, or only the levels whose elevation is not above top."""
    shown = {i for i, level in project.levels.items()
             if top is None or level.elevation <= top}
    shapes = outlines(project)
    meshes = [wall_mesh(w, project.levels[w.level_id].elevation, in_wall(project, w.id),
                        shapes[w.id])
              for w in project.walls.values() if w.level_id in shown]
    meshes += [slab_mesh(s, project.levels[s.level_id].elevation)
               for s in project.slabs.values() if s.level_id in shown]
    return np.vstack(meshes).astype(np.float32) if meshes else np.empty((0, 6), np.float32)
