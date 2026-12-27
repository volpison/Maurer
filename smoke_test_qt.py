# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Opens the real window, draws a room with mouse clicks and exits.

    python smoke_test_qt.py [screenshot.png]
"""

import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from maurer.storage import project_file
from maurer.ui.main_window import MainWindow

app = QApplication(sys.argv[:1])
window = MainWindow()
window.show()
QTest.qWait(300)

for corner in [(0, 0), (6, 0), (6, 4), (0, 4), (0, 0)]:
    position = window.plan.to_screen(corner).toPoint()
    QTest.mouseClick(window.plan, Qt.LeftButton, Qt.NoModifier, position)
window.plan.cancel()
for kind, point in [("door", (1.5, 0)), ("window", (4.5, 0)), ("window", (6, 2))]:
    window.choose_tool(kind)
    position = window.plan.to_screen(point).toPoint()
    QTest.mouseClick(window.plan, Qt.LeftButton, Qt.NoModifier, position)
position = window.plan.to_screen((4.5, 0)).toPoint()
QTest.mouseClick(window.plan, Qt.RightButton, Qt.NoModifier, position)
selected = window.plan.selected
assert window.history.project.openings[selected].kind == "window", "window not selected"
window.properties.spins["width"].setValue(1.5)
assert window.history.project.openings[selected].width == 1.5, "width not changed"
window.view.frame_all()
QTest.qWait(300)

assert len(window.history.project.walls) == 4, "four walls expected"
assert len(window.history.project.openings) == 3, "three openings expected"
assert not window.view.failed, "3D view failed to start"
image = window.view.grabFramebuffer()
colours = {image.pixel(x, y) for x in range(0, image.width(), 8)
           for y in range(0, image.height(), 8)}
assert len(colours) > 2, "3D view shows no walls"
if len(sys.argv) > 1:
    assert window.grab().save(sys.argv[1]), "screenshot could not be saved"
# A size still being typed is part of what Ctrl+S saves.
with tempfile.TemporaryDirectory() as folder:
    window.path = str(Path(folder) / "typed.maurer")
    spin = window.properties.spins["width"]
    window.activateWindow()
    spin.setFocus()
    QTest.qWait(100)
    spin.selectAll()
    QTest.keyClicks(spin, "1.30")
    QTest.keyClick(spin, Qt.Key_S, Qt.ControlModifier)
    QTest.qWait(100)
    assert project_file.load(window.path).openings[selected].width == 1.3, "typed size not saved"
# A size still being typed survives a change of tool.
spin.setFocus()
spin.selectAll()
QTest.keyClicks(spin, "1.10")
window.choose_tool("wall")
assert window.history.project.openings[selected].width == 1.1, "typed size lost on tool change"
# A floor on the ground level, then a second level with a wall and a roof on top.
def click(point, button=Qt.LeftButton):
    QTest.mouseClick(window.plan, button, Qt.NoModifier, window.plan.to_screen(point).toPoint())


window.choose_tool("slab")
click((0, 0))
click((6, 4))
window.add_level()
before = window.level_bar.elevation.value()
window.level_bar.elevation.stepUp()
assert round(window.level_bar.elevation.value() - before, 3) == 0.05, "elevation step"
window.level_bar.elevation.stepDown()
window.choose_tool("wall")
click((0, 0))
click((6, 0))
window.plan.cancel()
window.add_level()
window.choose_tool("slab")
click((0, 0))
click((6, 4))
click((3, 2), Qt.RightButton)
project = window.history.project
assert (len(project.levels), len(project.slabs)) == (3, 2), "levels or slabs missing"
assert window.plan.selected in project.slabs, "slab not selected"
window.upper_hidden.setChecked(True)
window.choose_level(1)
# A click just outside a corner takes the outer face of the walls.
click((-0.1, -0.1))
assert window.plan.start == (-0.075, -0.075), f"outer corner not snapped: {window.plan.start}"
window.plan.cancel()
assert window.view.top == 0.0, "upper levels not hidden"
window.upper_hidden.setChecked(False)
window.view.frame_all()
QTest.qWait(300)
if len(sys.argv) > 1:
    window.grab().save(sys.argv[1])
window.history.mark_saved()  # close without the "unsaved" question
window.close()
print("smoke test passed")
