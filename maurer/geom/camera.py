# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""An orbit camera: a matrix from a target, two angles and a distance."""

import numpy as np

FIELD_OF_VIEW = np.radians(45)  # vertical


def framing_distance(radius: float, aspect: float) -> float:
    """How far to stand so that a sphere of this radius fits the view, with a small margin."""
    half = np.arctan(np.tan(FIELD_OF_VIEW / 2) * min(1.0, aspect))
    return float(radius / np.sin(half) * 1.1)


def view_projection(target, yaw: float, pitch: float, distance: float, aspect: float) -> np.ndarray:
    """4x4 row-major matrix, angles in radians, z up. Pitch must stay below 90 degrees."""
    target = np.asarray(target, dtype=float)
    back = np.array([np.cos(pitch) * np.cos(yaw), np.cos(pitch) * np.sin(yaw), np.sin(pitch)])
    eye = target + back * distance
    right = np.cross([0.0, 0.0, 1.0], back)
    right /= np.linalg.norm(right)
    up = np.cross(back, right)

    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = right, up, back
    view[:3, 3] = -view[:3, :3] @ eye

    near, far = distance / 100, distance * 10
    focal = 1 / np.tan(FIELD_OF_VIEW / 2)
    lens = np.array([
        [focal / aspect, 0, 0, 0],
        [0, focal, 0, 0],
        [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
        [0, 0, -1, 0],
    ])
    return lens @ view
