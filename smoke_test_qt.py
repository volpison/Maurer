# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Opens the real window, draws a room with mouse clicks and exits.

    python smoke_test_qt.py [screenshot.png]
"""

import os
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox, QProgressDialog, QToolTip

from maurer.core import levels, openings
from maurer.core.model import Project, Site, Wall
from maurer.geom import sunlight
from maurer.storage import project_file
from maurer.ui.heat_dialog import HeatDialog
from maurer.ui.main_window import MainWindow
from maurer.ui.site_dialog import SiteDialog
from maurer.ui.sunlight_dialog import SunlightDialog
from maurer.ui.text_dialog import TextDialog
from maurer.ui.view3d import View3D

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
# Naming the room: a click inside asks for the name, one Undo takes it back.
window.choose_tool("room")
with patch.object(QInputDialog, "getText", return_value=("Kitchen", True)):
    position = window.plan.to_screen((2, 2)).toPoint()
    QTest.mouseClick(window.plan, Qt.LeftButton, Qt.NoModifier, position)
assert [n.name for n in window.history.project.room_names.values()] == ["Kitchen"], "not named"
window.undo()
assert not window.history.project.room_names, "name not undone"
window.redo()
# A floor on the ground level, then a second level with a wall and a roof on top.
def click(point, button=Qt.LeftButton):
    QTest.mouseClick(window.plan, button, Qt.NoModifier, window.plan.to_screen(point).toPoint())


# An L-shaped floor, corner by corner: a crossing corner is refused, the first one closes it.
window.choose_tool("slab")
for corner in [(0, 0), (6, 0), (6, 2)]:
    click(corner)
click((3, -1))
assert len(window.plan.corners) == 3, "a crossing side was accepted"
for corner in [(3, 2), (3, 4), (0, 4)]:
    click(corner)
QTest.keyClick(window.plan, Qt.Key_Backspace)
click((0, 4))
click((0, 0))
floor = next(iter(window.history.project.slabs.values()))
assert len(floor.outline) == 6 and not window.plan.corners, f"L-shaped floor: {floor.outline}"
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
# Removing the first corner while the button is still down must not end in a rectangle.
ends = [window.plan.to_screen(p).toPoint() for p in ((8, 3), (10, 4))]
QTest.mousePress(window.plan, Qt.LeftButton, Qt.NoModifier, ends[0])
QTest.keyClick(window.plan, Qt.Key_Backspace)
assert window.plan._pressed is None, "drag kept without a corner"
QTest.mouseRelease(window.plan, Qt.LeftButton, Qt.NoModifier, ends[1])
# Dragging draws a rectangle.
ends = [window.plan.to_screen(p).toPoint() for p in ((0, 0), (6, 4))]
QTest.mousePress(window.plan, Qt.LeftButton, Qt.NoModifier, ends[0])
QTest.mouseMove(window.plan, ends[1])
QTest.mouseRelease(window.plan, Qt.LeftButton, Qt.NoModifier, ends[1])
click((3, 2), Qt.RightButton)
project = window.history.project
assert (len(project.levels), len(project.slabs)) == (3, 2), "levels or slabs missing"
assert window.plan.selected in project.slabs, "slab not selected"
window.upper_hidden.setChecked(True)
window.choose_level(1)
# A click just outside a corner takes the outer face of the walls.
click((-0.1, -0.1))
assert window.plan.corners == [(-0.075, -0.075)], f"corner not snapped: {window.plan.corners}"
window.plan.cancel()
for corner in [(8, 0), (10, 0), (8, 2)]:
    click(corner)
QTest.keyClick(window.plan, Qt.Key_Return)
assert len(window.history.project.slabs) == 3, "Enter did not close the slab"
assert window.view.top == 0.0, "upper levels not hidden"
window.upper_hidden.setChecked(False)
window.view.frame_all()
QTest.qWait(300)
if len(sys.argv) > 1:
    window.grab().save(sys.argv[1])
window.history.mark_saved()  # close without the "unsaved" question
window.close()
# The location: set in its dialog, one Undo takes it back, and unchanged values add no step.
def fill(dialog):
    dialog.boxes["latitude"].setValue(-10.5)
    dialog.boxes["north"].setValue(90)
    return True


with patch.object(SiteDialog, "exec", fill):
    window.edit_site()
    assert window.history.project.site.north == 90, "location not set"
    window.undo()
    assert window.history.project.site is None, "location not undone"
    window.redo()
    window.history.mark_saved()
    window.edit_site()
    assert not window.history.unsaved, "the same values counted as a change"

# The sun study: the bar appears, the sun moves with the time, and nothing is changed.
window.sun_shown.setChecked(True)
drawn = []
if isinstance(window.view, View3D):
    real = window.view._draw_shadow_map
    window.view._draw_shadow_map = lambda: drawn.append(True) or real()
window.sun_bar.time.setValue(12 * 12)
app.processEvents()
window.view.grab()
assert drawn or not isinstance(window.view, View3D), "no shadow pass"
assert not window.sun_bar.isHidden() and "high" in window.sun_bar.info.text(), "no sun at noon"
assert not getattr(window.view, "shadows_failed", False), "the shadow map was not made"
window.sun_bar.time.setValue(0)
window.view.grab()
assert "below the horizon" in window.sun_bar.info.text(), "sun up at midnight"
assert not window.history.unsaved, "looking at the sun counted as a change"
window.sun_shown.setChecked(False)
assert window.sun_bar.isHidden(), "the sun bar stayed"

# Asking for the sun without a location keeps what was being drawn.
kept = window.history.project.site
window.history.project.site = None
window.plan.start = (1.0, 1.0)
with patch.object(SiteDialog, "exec", return_value=False):
    window.sun_shown.setChecked(True)
assert not window.sun_shown.isChecked(), "the study stayed on without a location"
assert window.plan.start == (1.0, 1.0), "the drawing was lost"
window.plan.cancel()
window.history.project.site = kept

# The sunlight table: a row points out its window in the plan, and closing puts things back.
def read_table(dialog):
    assert dialog.year_table.columnCount() == 14, "not twelve months"
    for table in (dialog.day_table, dialog.year_table):
        width = table.columnWidth(0)
        table.horizontalHeader().resizeSection(0, width + 50)
        assert table.columnWidth(0) == width + 50, "the column cannot be widened"
    counted = sunlight.windows(window.history.project)[0]
    assert counted and dialog.day_table.rowCount() == len(counted), "windows missing"
    dialog.day_table.setCurrentCell(len(counted) - 1, 0)
    assert window.plan.selected == counted[-1].id, "another window was shown"
    seen.append(True)
    return False


seen, before = [], (window.plan.level, window.plan.selected)
window.history.mark_saved()
with patch.object(SunlightDialog, "exec", read_table):
    window.sunlight_report()
assert seen and (window.plan.level, window.plan.selected) == before, "the plan stayed changed"
assert not window.history.unsaved, "reading the table counted as a change"
with (patch.object(QProgressDialog, "wasCanceled", return_value=True),
      patch.object(SunlightDialog, "exec") as opened):
    window.sunlight_report()
assert not opened.called, "a cancelled study still opened the table"



# A Cancel click that arrives during the very last progress step still counts.
def slow_study(*args):
    keep_going = args[-1]
    keep_going(0, 2)
    time.sleep(0.7)  # long enough for the progress bar to show
    keep_going(1, 2)
    bar = next(w for w in app.topLevelWidgets()
               if isinstance(w, QProgressDialog) and w.isVisible())
    QTimer.singleShot(0, bar.cancel)
    nothing = [[sunlight.Sunlight(0, 0)] * len(args[3]) for _window in args[2]]
    return nothing if keep_going(2, 2) else None


with (patch.object(sunlight, "study", slow_study),
      patch.object(SunlightDialog, "exec") as opened):
    window.sunlight_report()
assert not opened.called, "the last Cancel click was lost"

# Edit as text: a mistake keeps the window open, a good change is one undo step.
def edit_text(dialog):
    written = dialog.text.toPlainText()
    dialog.show()
    dialog.text.setPlainText(written.replace('"height"', '"hight"'))
    dialog.accept()
    assert dialog.result_project is None and "missing" in dialog.problem.text(), "mistake accepted"
    assert dialog.isVisible(), "the window closed on a mistake"
    dialog.text.setPlainText(written.replace('"thickness": 0.', '"thickness": 0.1'))
    dialog.accept()
    assert dialog.result_project is not None, dialog.problem.text()
    return True


window.history.mark_saved()
before = window.history.project
wall_id = next(iter(before.walls))
window.plan.level = before.walls[wall_id].level_id
window.select(wall_id)
with patch.object(TextDialog, "exec", edit_text):
    window.edit_as_text()
assert window.history.project.walls[wall_id] != before.walls[wall_id], "the text was not applied"
window.undo()
assert window.history.project == before, "one undo did not take the change back"


def raise_level(dialog):
    written = dialog.text.toPlainText()
    dialog.text.setPlainText(written.replace(f'"level_id": {first_level}',
                                             f'"level_id": {other_level}'))
    dialog.accept()
    assert dialog.result_project is not None, dialog.problem.text()
    return True


window.history.project = before.copy()
first_level = before.walls[wall_id].level_id
other_level = levels.add(window.history.project).id  # empty, so the wall moves freely
window.history.project.openings.clear()
window.plan.level = first_level
window.select(wall_id)
with patch.object(TextDialog, "exec", raise_level):
    window.edit_as_text()
assert window.plan.level == other_level, "the plan did not follow the wall"
window.undo()
assert window.plan.level == first_level and window.plan.selected == wall_id, "undo left the plan"
window.redo()
assert window.plan.level == other_level, "redo left the plan"
window.undo()
window.history.project = before

window.plan.selected = None
with patch.object(TextDialog, "exec") as opened:
    window.edit_as_text()
assert not opened.called, "opened with nothing selected"

# The heat estimate: choices change the table without another study, and are remembered.
def read_estimate(dialog):
    rooms_count = dialog.table.rowCount()
    assert rooms_count and len(dialog.results) == rooms_count, "no rooms estimated"
    def shown():
        return [[dialog.table.item(r, c).text() for c in range(dialog.table.columnCount())]
                for r in range(rooms_count)]

    # Typing a number keeps the other bound until it is complete, and Enter stays in the window.
    dialog.show()
    dialog.activateWindow()
    dialog.high.setFocus()
    dialog.high.selectAll()
    QTest.keyClicks(dialog.high, "25")
    QTest.keyClick(dialog.high, Qt.Key_Return)
    assert dialog.choices()[:2] == (18.0, 25.0), f"typing changed {dialog.choices()[:2]}"
    assert dialog.isVisible(), "Enter closed the window"

    with patch.object(sunlight, "power", side_effect=AssertionError("studied again")):
        dialog.low.setValue(35)
        assert dialog.high.value() == 35, "highest stayed below lowest"
        for change in (lambda: dialog.walls.setCurrentIndex(2),
                       lambda: dialog.windows.setCurrentIndex(1),
                       lambda: dialog.roof.setCurrentIndex(2),
                       lambda: dialog.wall_colour.setCurrentIndex(2),
                       lambda: dialog.roof_colour.setCurrentIndex(0)):
            before = shown()
            change()
            assert shown() != before, "the table did not follow a choice"

    # Both ends of the curve are midnight, with the value the day ends with.
    curve = dialog.curve
    plot = curve._plot()
    for x in (plot.left() + 1, plot.right() - 1):
        QTest.mouseMove(curve, QPoint(round(x), round(plot.center().y())))
        QApplication.sendEvent(curve, QMouseEvent(
            QEvent.MouseMove, QPointF(x, plot.center().y()), QPointF(x, plot.center().y()),
            Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        assert QToolTip.text().startswith("00:00"), f"midnight reads {QToolTip.text()!r}"
        assert f"Room {curve.room[-1]:.1f}" in QToolTip.text(), "not the end-of-day value"
    dialog.table.selectRow(rooms_count - 1)
    assert dialog.curve.name == dialog.names[-1][0], "the curve shows another room"
    assert not dialog.grab().isNull()
    seen.append(True)
    return False


seen = []
window.history.mark_saved()
with patch.object(HeatDialog, "exec", read_estimate):
    window.heat_estimate()
assert seen and window.heat_choices == (35.0, 35.0, 2, True, 2, 2, 0), "choices not remembered"
assert not window.history.unsaved, "the estimate counted as a change"
with (patch.object(QProgressDialog, "wasCanceled", return_value=True),
      patch.object(HeatDialog, "exec") as opened):
    window.heat_estimate()
assert not opened.called, "a cancelled estimate still opened"

# A window shared by two rooms of the same size names both of them.
ends = [((0, 0), (6, 0)), ((6, 0), (6, 4)), ((6, 4), (0, 4)), ((0, 4), (0, 0)), ((3, 0), (3, 4))]
twins = Project(walls={i + 2: Wall(i + 2, 1, a, b, 0.2, 2.8) for i, (a, b) in enumerate(ends)},
                next_id=30)
openings.add(twins, openings.draft(twins, 4, "window", 3.0))
report = SunlightDialog(twins, Site(-23, -50, -3, 0), date(2026, 6, 21))
named = report.day_table.item(0, 0).text().split(", ")
assert len(named) == 2 and named[0] == named[1], f"expected both rooms, got {named}"
report.deleteLater()

# A file changed elsewhere is not written over without asking.
with tempfile.TemporaryDirectory() as folder:
    target = Path(folder) / "shared.maurer"
    assert window._write(str(target)), "not saved"
    target.write_bytes(target.read_bytes() + b"\n")
    outside = target.read_bytes()
    window.draw_wall((20, 0), (24, 0))
    with patch.object(window, "_ask_overwrite", return_value=QMessageBox.Cancel) as asked:
        assert not window.save(), "saved although cancelled"
    assert asked.called and target.read_bytes() == outside, "outside change overwritten"
    with patch.object(window, "_ask_overwrite", return_value=QMessageBox.Save):
        assert window.save(), "not saved over"
    with patch.object(window, "_ask_overwrite") as asked:
        assert window.save() and not asked.called, "asked again after saving"

        # The same file under another spelling, one that cannot be read, and an unknown past.
        other = Path(folder) / "link.maurer"
        os.link(target, other)
        target.write_bytes(target.read_bytes() + b"\n")
        assert window._doubt_about(str(other)), "another name for the file was not checked"
        with patch.object(project_file, "mark", side_effect=PermissionError):
            assert "cannot tell" in window._doubt_about(str(target)), "unreadable file passed"
        window.mark = None
        assert "cannot tell" in window._doubt_about(str(target)), "unknown past passed"

# The real dialog: Cancel is the default and what Esc does.
shown = []
with patch.object(QMessageBox, "exec", lambda box: shown.append(box) or QMessageBox.Cancel):
    window._ask_overwrite("It changed.")
box = shown[0]
assert box.defaultButton() is box.escapeButton() is box.button(QMessageBox.Cancel)
assert box.button(QMessageBox.Save).text() == "Save over it"
assert box.button(QMessageBox.SaveAll).text() == "Save as…"

print("smoke test passed")
