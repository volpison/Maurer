# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The 3D view (OpenGL 2.1, to run on modest graphics chips)."""

import logging
from contextlib import suppress
from math import radians

import numpy as np
from OpenGL import GL
from OpenGL.GL import shaders
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QLabel

from maurer.geom.camera import framing_distance, view_projection
from maurer.geom.shadow import ground_mesh, light_matrix
from maurer.geom.solids import project_mesh

log = logging.getLogger(__name__)

VERTEX = """
#version 120
attribute vec3 position;
attribute vec3 normal;
uniform mat4 matrix;
uniform mat4 light_matrix;
uniform vec3 sun;
uniform float offset;
varying float facing;
varying vec3 in_map;
void main() {
    facing = max(dot(normal, sun), 0.0);
    // Looking a little way out along the normal keeps a surface from shading itself.
    in_map = (light_matrix * vec4(position + normal * offset, 1.0)).xyz * 0.5 + 0.5;
    gl_Position = matrix * vec4(position, 1.0);
}
"""
FRAGMENT = """
#version 120
uniform vec3 colour;
uniform float ambient;
uniform float direct;
uniform float least;
uniform bool shadows;
uniform sampler2D shadow_map;
uniform float texel;
varying float facing;
varying vec3 in_map;
void main() {
    float open_sky = 1.0;
    if (shadows && all(greaterThanEqual(in_map, vec3(0.0))) && all(lessThanEqual(in_map, vec3(1.0)))) {
        open_sky = 0.0;
        for (int x = -1; x <= 1; x++)
            for (int y = -1; y <= 1; y++)
                open_sky += step(in_map.z - 0.0005,
                                 texture2D(shadow_map, in_map.xy + vec2(x, y) * texel).r);
        open_sky /= 9.0;
    }
    gl_FragColor = vec4(colour * (ambient + direct * (facing > 0.0 ? least + (1.0 - least) * facing : 0.0) * open_sky), 1.0);
}
"""
DEPTH_VERTEX = """
#version 120
attribute vec3 position;
uniform mat4 light_matrix;
void main() { gl_Position = light_matrix * vec4(position, 1.0); }
"""
DEPTH_FRAGMENT = """
#version 120
void main() { gl_FragColor = vec4(1.0); }
"""

BUILDING = (0.82, 0.76, 0.68)
GROUND = (0.56, 0.60, 0.50)
LAMP = np.array([0.4, -0.7, 0.6]) / np.linalg.norm([0.4, -0.7, 0.6])  # without the sun study
SHADOW_SIZE = 2048  # texels along each side of the shadow map


NO_OPENGL = ("The 3D view is not available because the graphics driver is not working.\n\n"
             "You can keep working in the plan. To get 3D back, restart the computer or "
             "update the graphics driver, then open Maurer again.")


def _compile(vertex=VERTEX, fragment=FRAGMENT):
    return shaders.compileProgram(
        shaders.compileShader(vertex, GL.GL_VERTEX_SHADER),
        shaders.compileShader(fragment, GL.GL_FRAGMENT_SHADER),
        validate=False)


def _create_shadow_map():
    """A depth-only framebuffer and the texture it draws into."""
    texture = GL.glGenTextures(1)
    GL.glBindTexture(GL.GL_TEXTURE_2D, texture)
    GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_DEPTH_COMPONENT24, SHADOW_SIZE, SHADOW_SIZE, 0,
                    GL.GL_DEPTH_COMPONENT, GL.GL_FLOAT, None)
    for name, value in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_NEAREST),
                        (GL.GL_TEXTURE_MAG_FILTER, GL.GL_NEAREST),
                        (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE),
                        (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)):
        GL.glTexParameteri(GL.GL_TEXTURE_2D, name, value)
    GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
    frame = GL.glGenFramebuffers(1)
    GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, frame)
    GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_DEPTH_ATTACHMENT, GL.GL_TEXTURE_2D,
                              texture, 0)
    GL.glDrawBuffer(GL.GL_NONE)
    GL.glReadBuffer(GL.GL_NONE)
    if GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER) != GL.GL_FRAMEBUFFER_COMPLETE:
        GL.glDeleteFramebuffers(1, [frame])
        GL.glDeleteTextures(1, [texture])
        raise RuntimeError("the shadow framebuffer is incomplete")
    return frame, texture


def _draw(program, first, count, names=("position", "normal")):
    """Draw part of the bound buffer of x, y, z, nx, ny, nz rows."""
    used = []
    for index, name in enumerate(names):
        location = GL.glGetAttribLocation(program, name)
        GL.glEnableVertexAttribArray(location)
        GL.glVertexAttribPointer(location, 3, GL.GL_FLOAT, False, 24,
                                 GL.ctypes.c_void_p(index * 12))
        used.append(location)
    GL.glDrawArrays(GL.GL_TRIANGLES, first, count)
    for location in used:
        GL.glDisableVertexAttribArray(location)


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

    def set_sun(self, direction):
        pass


class View3D(QOpenGLWidget):
    shadows_unavailable = Signal()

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
        self.shadows_failed = False
        self.sun = None  # the direction to the sun while the sun study is on
        self._program = self._depth_program = None
        self._buffer = None
        self._shadow = None  # framebuffer and texture
        self._shadow_dirty = True
        self._ground_count, self._cast = 0, (0, 0)
        self._light, self._offset = np.eye(4, dtype=np.float32), 0.0
        self._build()
        self._drag_from = None

    def _build(self):
        self._mesh = project_mesh(self.history.project, self.top)
        self._study_mesh = None  # ground and shadow casters, made when the study needs them
        self._dirty = True

    def _study_geometry(self):
        project = self.history.project
        # Hidden levels still cast their shadows: hiding them is only a way to look inside.
        casters = self._mesh if self.top is None else project_mesh(project)
        return ground_mesh(project, casters), casters

    def refresh(self):
        self._build()
        self.update()

    def set_sun(self, direction):
        if (direction is None) != (self.sun is None):
            self._dirty = True  # the buffer holds more while the study is on
        self.sun = None if direction is None else np.array(direction, float)
        self._shadow_dirty = True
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
        self._shadow = None  # a new context has none
        self.shadows_failed = False
        try:
            self._program = _compile()
            self._buffer = GL.glGenBuffers(1)
            self._dirty = True
        except Exception:  # driver problems must not take the plan editor down
            log.exception("3D view could not start")
            self.failed = True

    def _make_shadow_map(self):
        """Only once the study needs it, so that the plain view never depends on it."""
        try:
            self._depth_program = _compile(DEPTH_VERTEX, DEPTH_FRAGMENT)
            self._shadow = _create_shadow_map()
        except Exception:  # the view still works, only without shadows
            log.exception("Shadows are not available")
            self.shadows_failed = True
            self.shadows_unavailable.emit()
        with suppress(Exception):  # without framebuffers nothing was changed
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.defaultFramebufferObject())

    def _draw_shadow_map(self):
        viewport = GL.glGetIntegerv(GL.GL_VIEWPORT)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._shadow[0])
        GL.glViewport(0, 0, SHADOW_SIZE, SHADOW_SIZE)
        GL.glClear(GL.GL_DEPTH_BUFFER_BIT)
        GL.glUseProgram(self._depth_program)
        GL.glUniformMatrix4fv(GL.glGetUniformLocation(self._depth_program, "light_matrix"),
                              1, GL.GL_TRUE, self._light)
        _draw(self._depth_program, *self._cast, ("position",))
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.defaultFramebufferObject())
        GL.glViewport(*viewport)

    def paintGL(self):
        if self.failed:  # not even clearing is safe without a working context
            return
        GL.glClearColor(0.16, 0.18, 0.21, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        study = self.sun is not None
        if not len(self._mesh) and not study:
            return
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._buffer)
        if self._dirty:  # one buffer: what is seen, then what only the study needs
            parts = [self._mesh]
            if study:
                if self._study_mesh is None:
                    self._study_mesh = self._study_geometry()
                ground, casters = self._study_mesh
                parts.append(ground)
                # The part of the buffer that casts shadows: hidden levels need their own copy.
                first = 0
                if casters is not self._mesh:
                    parts.append(casters)
                    first = len(self._mesh) + len(ground)
                self._ground_count, self._cast = len(ground), (first, len(casters))
            data = np.vstack(parts)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, data.nbytes, data, GL.GL_STATIC_DRAW)
            self._dirty, self._shadow_dirty = False, True
        up = study and self.sun[2] > 0.0
        shadows = up and self._cast[1] > 0
        if shadows and self._shadow is None and not self.shadows_failed:
            self._make_shadow_map()
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._buffer)
        shadows = shadows and self._shadow is not None
        if shadows and self._shadow_dirty:  # the camera does not change any of this
            ground, casters = self._study_mesh
            found, width = light_matrix(self.sun, np.vstack([ground, casters]))
            self._light = found.astype(np.float32)
            self._offset = 1.5 * width / SHADOW_SIZE
            self._draw_shadow_map()
            self._shadow_dirty = False

        GL.glUseProgram(self._program)

        def place(name):
            return GL.glGetUniformLocation(self._program, name)

        matrix = view_projection(self.target, self.yaw, self.pitch, self.distance,
                                 self.width() / max(1, self.height()))
        GL.glUniformMatrix4fv(place("matrix"), 1, GL.GL_TRUE, matrix.astype(np.float32))
        GL.glUniformMatrix4fv(place("light_matrix"), 1, GL.GL_TRUE, self._light)
        GL.glUniform3f(place("sun"), *(self.sun if study else LAMP))
        GL.glUniform1f(place("ambient"), (0.45 if up else 0.3) if study else 0.45)
        GL.glUniform1f(place("direct"), (0.55 if up else 0.0) if study else 0.55)
        # In the study, a low sun must still tell sunlit from shaded clearly.
        GL.glUniform1f(place("least"), 0.4 if study else 0.0)
        GL.glUniform1f(place("offset"), self._offset)
        GL.glUniform1f(place("texel"), 1.0 / SHADOW_SIZE)
        GL.glUniform1i(place("shadows"), int(shadows))
        GL.glUniform1i(place("shadow_map"), 0)
        if shadows:
            GL.glActiveTexture(GL.GL_TEXTURE0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, self._shadow[1])
        GL.glUniform3f(place("colour"), *BUILDING)
        _draw(self._program, 0, len(self._mesh))
        if study:
            GL.glUniform3f(place("colour"), *GROUND)
            _draw(self._program, len(self._mesh), self._ground_count)
        GL.glBindTexture(GL.GL_TEXTURE_2D, 0)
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
