# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Maurer with a graphics driver that does not work.

    python smoke_test_no_opengl.py
"""

import sys
from unittest import mock

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from maurer.core.model import Site
from maurer.ui import view3d
from maurer.ui.main_window import MainWindow

app = QApplication(sys.argv[:1])

with mock.patch.object(view3d, "opengl_works", return_value=False):
    window = MainWindow()
window.plan.to_plan(QPointF(0, 0))  # before any resize event
window.show()
app.processEvents()
window.draw_wall((0, 0), (4, 0))
window.view.frame_all()
window.history.project.site = Site(-10.5, -40.25, -3, 0)
window.sun_shown.setChecked(True)  # the sun's position is still shown
window.plan.grab()
assert not window.sun_bar.isHidden(), "no sun bar"
assert any(word in window.sun_bar.info.text() for word in ("high", "below the horizon")), \
    "no word about the sun"
assert isinstance(window.view, view3d.NoView3D), "the 3D view was still created"
assert len(window.history.project.walls) == 1, "could not draw without 3D"
print("no-OpenGL smoke test passed")
