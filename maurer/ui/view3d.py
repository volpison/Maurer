# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The 3D view (OpenGL 2.1, to run on modest graphics chips)."""

import logging
from math import radians

import numpy as np
from OpenGL import GL
from OpenGL.GL import shaders
from PySide6.QtCore import Qt
from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QLabel

from maurer.geom.camera import framing_distance, view_projection
from maurer.geom.solids import project_mesh

log = logging.getLogger(__name__)

VERTEX = """
#version 120
attribute vec3 position;
attribute vec3 normal;
uniform mat4 matrix;
varying float light;
void main() {
    light = 0.45 + 0.55 * max(dot(normal, normalize(vec3(0.4, -0.7, 0.6))), 0.0);
    gl_Position = matrix * vec4(position, 1.0);
}
"""
FRAGMENT = """
#version 120
varying float light;
void main() { gl_FragColor = vec4(vec3(0.82, 0.76, 0.68) * light, 1.0); }
"""


NO_OPENGL = ("The 3D view is not available because the graphics driver is not working.\n\n"
             "You can keep working in the plan. To get 3D back, restart the computer or "
             "update the graphics driver, then open Maurer again.")


def _compile():
    return shaders.compileProgram(
        shaders.compileShader(VERTEX, GL.GL_VERTEX_SHADER),
        shaders.compileShader(FRAGMENT, GL.GL_FRAGMENT_SHADER),
        validate=False)


def opengl_works() -> bool:
    """Try the 3D view's shaders off screen, before any OpenGL widget exists."""
    context = QOpenGLContext()
    if not context.create():
        return False
    surface = QOffscreenSurface()
    surface.setFormat(context.format())
    surface.create()
    if not context.makeCurrent(surface):
        return False
    try:
        GL.glDeleteProgram(_compile())
        return True
    except Exception:  # whatever a broken driver raises
        log.exception("OpenGL is not usable")
        return False
    finally:
        context.doneCurrent()


def create_view(history):
    return View3D(history) if opengl_works() else NoView3D(history)


class NoView3D(QLabel):
    """Stands in for the 3D view, so that the plan keeps working."""

    def __init__(self, history):
        super().__init__(NO_OPENGL)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignCenter)
        self.setMargin(24)
        self.setMinimumSize(300, 300)
        self.history = history
        self.top = None

    def refresh(self):
        pass

    def frame_all(self):
        pass


class View3D(QOpenGLWidget):
    def __init__(self, history):
        super().__init__()
        surface = QSurfaceFormat()
        surface.setDepthBufferSize(24)
        surface.setSamples(4)
        self.setFormat(surface)
        self.setMinimumSize(300, 300)
        self.history = history
        self.top = None  # hide levels above this elevation
        self.yaw, self.pitch, self.distance = radians(-60), radians(35), 18.0
        self.target = np.array([4.0, 3.0, 1.0])
        self.failed = False
        self._program = None
        self._buffer = None
        self._mesh = project_mesh(history.project)
        self._dirty = True
        self._drag_from = None

    def refresh(self):
        self._mesh = project_mesh(self.history.project, self.top)
        self._dirty = True
        self.update()

    def frame_all(self):
        """Point the camera at the whole building."""
        if len(self._mesh):
            low, high = self._mesh[:, :3].min(axis=0), self._mesh[:, :3].max(axis=0)
            self.target = (low + high) / 2
            self.distance = max(8.0, framing_distance(
                float(np.linalg.norm(high - low)) / 2, self.width() / max(1, self.height())))
            self.update()

    def initializeGL(self):
        try:
            self._program = _compile()
            self._buffer = GL.glGenBuffers(1)
            self._dirty = True
        except Exception:  # driver problems must not take the plan editor down
            log.exception("3D view could not start")
            self.failed = True

    def paintGL(self):
        if self.failed:  # not even clearing is safe without a working context
            return
        GL.glClearColor(0.16, 0.18, 0.21, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        if not len(self._mesh):
            return
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glUseProgram(self._program)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._buffer)
        if self._dirty:
            GL.glBufferData(GL.GL_ARRAY_BUFFER, self._mesh.nbytes, self._mesh, GL.GL_STATIC_DRAW)
            self._dirty = False
        matrix = view_projection(self.target, self.yaw, self.pitch, self.distance,
                                 self.width() / max(1, self.height()))
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(self._program, "matrix"),
                              1, GL.GL_TRUE, matrix.astype(np.float32))
        for index, name in enumerate(("position", "normal")):
            location = GL.glGetAttribLocation(self._program, name)
            GL.glEnableVertexAttribArray(location)
            GL.glVertexAttribPointer(location, 3, GL.GL_FLOAT, False, 24,
                                     GL.ctypes.c_void_p(index * 12))
        GL.glDrawArrays(GL.GL_TRIANGLES, 0, len(self._mesh))
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        GL.glUseProgram(0)

    def mousePressEvent(self, event):
        self._drag_from = event.position()

    def mouseMoveEvent(self, event):
        if self._drag_from is None or not event.buttons() & Qt.LeftButton:
            return
        moved = event.position() - self._drag_from
        self._drag_from = event.position()
        self.yaw -= moved.x() * 0.01
        self.pitch = min(radians(89), max(radians(5), self.pitch + moved.y() * 0.01))
        self.update()

    def wheelEvent(self, event):
        self.distance = min(100_000.0, max(2.0, self.distance * 0.999 ** event.angleDelta().y()))
        self.update()
