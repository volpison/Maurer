# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The ground that receives shadows, and the sun's own camera for the shadow map."""

from itertools import product

import numpy as np

from maurer.core.model import Project


def ground_mesh(project: Project, mesh: np.ndarray) -> np.ndarray:
    """A flat square under the lowest wall foot or slab, as rows of x, y, z, nx, ny, nz."""
    feet = [project.levels[w.level_id].elevation for w in project.walls.values()] or [0.0]
    tops = [project.levels[s.level_id].elevation for s in project.slabs.values()]
    z = min(feet + tops) - 0.005  # just below, so floors do not flicker
    low, high = ((mesh[:, :3].min(axis=0), mesh[:, :3].max(axis=0)) if len(mesh)
                 else (np.zeros(3), np.zeros(3)))
    margin = max(10.0, 3 * float(high[2] - low[2]))
    x0, y0 = low[:2] - margin
    x1, y1 = high[:2] + margin
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y0), (x1, y1), (x0, y1))
    return np.array([[x, y, z, 0, 0, 1] for x, y in corners], np.float32)


def light_matrix(sun, points: np.ndarray) -> tuple[np.ndarray, float]:
    """An orthographic 4x4 matrix looking from the sun that holds all the points.

    Also returns the width of the view in metres, to size one shadow-map texel.
    """
    back = np.asarray(sun, float) / np.linalg.norm(sun)
    helper = (0.0, 0.0, 1.0) if abs(back[2]) < 0.99 else (0.0, 1.0, 0.0)
    right = np.cross(helper, back)
    right /= np.linalg.norm(right)
    turn = np.array([right, np.cross(back, right), back])

    box = np.array(list(product(*zip(points[:, :3].min(axis=0),
                                     points[:, :3].max(axis=0), strict=True))))
    seen = box @ turn.T
    low, high = seen.min(axis=0) - 0.1, seen.max(axis=0) + 0.1
    matrix = np.eye(4)
    matrix[:3, :3] = turn * (2 / (high - low))[:, None]
    matrix[:3, 3] = -(high + low) / (high - low)
    matrix[2] *= -1  # the side towards the sun is the near one
    return matrix, float(max(high[:2] - low[:2]))
