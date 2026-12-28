# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The 2D plan: draw walls and slabs, place doors and windows, name rooms, pan and zoom."""

from math import ceil, cos, dist, floor, radians, sin

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from maurer.core import levels, openings, room_names, rooms, slabs, walls
from maurer.geom.joints import outlines
from maurer.ui import symbols

SNAP_PIXELS = 12
_NEEDS_WALL = "Choose Wall and draw one first: doors and windows go on walls."
EMPTY_HINTS = {
    "wall": "Click to start a wall, click again to end it.\nRight-click or Esc stops drawing.",
    "slab": "Click the corners of the slab, then the first one again (or press Enter).\n"
            "Drag for a rectangle. Backspace removes a corner; right-click or Esc cancels.",
    "door": _NEEDS_WALL,
    "window": _NEEDS_WALL,
    "room": "Choose Wall and close off a space first: names go inside rooms.",
}


class PlanView(QWidget):
    wall_drawn = Signal(object, object)  # start, end
    picked = Signal(object)  # element ID or None
    opening_placed = Signal(object)  # draft Opening
    slab_drawn = Signal(object)  # outline
    refused = Signal(str)  # why a click was not accepted
    name_asked = Signal(object, object)  # room, clicked spot

    def __init__(self, history):
        super().__init__()
        self.history = history
        self.selected = None
        self.level = 1  # the level being edited
        self.tool = "wall"  # or "door", "window", "slab", "room"
        self.sizes = {kind: dict(size) for kind, size in openings.DEFAULTS.items()}
        self.sizes["slab"] = {"thickness": slabs.THICKNESS}
        self.sizes["room"] = {}
        self._pointer = None
        self._joined = ((), {})  # the walls last joined, and their outlines
        self._rooms = ((), {})  # the walls last searched, and the rooms of each level
        self.scale = 50.0  # pixels per metre
        self.origin = None  # screen position of plan (0, 0)
        self.start = None  # first point of the wall being drawn
        self.hover = None
        self.corners = []  # of the slab being drawn
        self._pressed = None  # where the first slab corner was pressed, to tell a drag
        self._pan_from = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(300, 300)
        self.setCursor(Qt.CrossCursor)

    # Screen y grows downwards, plan y grows upwards.
    def _place_origin(self):
        """Also done on first use: with a broken driver, no resize event may come first."""
        if self.origin is None:
            self.origin = QPointF(self.width() * 0.2, self.height() * 0.8)

    def to_screen(self, point) -> QPointF:
        self._place_origin()
        return QPointF(self.origin.x() + point[0] * self.scale,
                       self.origin.y() - point[1] * self.scale)

    def to_plan(self, position: QPointF):
        self._place_origin()
        return ((position.x() - self.origin.x()) / self.scale,
                (self.origin.y() - position.y()) / self.scale)

    def _snapped(self, position):
        project = self.history.project
        under = levels.below(project, self.level)
        shown = {self.level} | ({under.id} if under else set())
        corners = []
        if self.tool == "slab":  # the faces of walls too, so floors can reach the outside
            corners = [(float(x), float(y)) for wall_id, outline in self._outlines().items()
                       if project.walls[wall_id].level_id in shown for x, y in outline]
        return walls.snap(self.to_plan(position), project, SNAP_PIXELS / self.scale,
                          levels=shown, corners=corners)

    def _walls_here(self):
        return [w for w in self.history.project.walls.values() if w.level_id == self.level]

    def _openings_here(self):
        project = self.history.project
        return [o for o in project.openings.values()
                if project.walls[o.wall_id].level_id == self.level]

    def _outlines(self):
        """The joined wall shapes, worked out again only when a wall has changed."""
        current = tuple(self.history.project.walls.values())
        if current != self._joined[0]:
            self._joined = (current, outlines(self.history.project))
        return self._joined[1]

    def rooms(self):
        """The rooms of each level, searched again only when a wall has changed."""
        project = self.history.project
        current = tuple(project.walls.values())
        if current != self._rooms[0]:
            self._rooms = (current, {
                level: rooms.find([w for w in current if w.level_id == level])
                for level in {w.level_id for w in current}})
        return self._rooms[1]

    def _paint_rooms(self, painter):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#eef4ea"))
        for room in self.rooms().get(self.level, ()):
            path = QPainterPath()
            for ring in (room.outline, *room.holes):
                path.addPolygon(QPolygonF([self.to_screen(p) for p in ring]))
                path.closeSubpath()
            painter.drawPath(path)

    def _paint_room_labels(self, painter):
        painter.setPen(QColor("#3f6b35"))
        metrics = painter.fontMetrics()
        line = metrics.height()
        for room in self.rooms().get(self.level, ()):
            area = f"{room.area:.2f} m²"
            named = room_names.inside(self.history.project, self.level, room)
            # The most that fits: name and area, else the name, else the area.
            choices = [[named[0].name, area], [named[0].name], [area]] if named else [[area]]
            for lines in choices:
                width = max(metrics.horizontalAdvance(text) for text in lines)
                height = metrics.ascent() + line * (len(lines) - 1)
                if rooms.fits(room, width / self.scale, height / self.scale):
                    at = self.to_screen(room.label)
                    painter.drawText(
                        QRectF(at.x() - width, at.y() - line, 2 * width, 2 * line),
                        Qt.AlignCenter, "\n".join(lines))
                    break  # when nothing fits, zooming in shows it

    def _paint_north(self, painter):
        """An arrow to true north in the top right corner, once a location is set."""
        site = self.history.project.site
        if site is None:
            return
        painter.save()
        painter.translate(self.width() - 34, 38)
        painter.setPen(QColor("#4a5560"))
        angle = radians(site.north)  # the letter stays upright beyond the tip
        painter.drawText(QRectF(26 * sin(angle) - 8, -26 * cos(angle) - 8, 16, 16),
                         Qt.AlignCenter, "N")
        painter.rotate(site.north)
        painter.setBrush(QColor("#4a5560"))
        painter.drawPolygon(QPolygonF([QPointF(0, -16), QPointF(6, 12),
                                       QPointF(0, 6), QPointF(-6, 12)]))
        painter.restore()

    def room_at(self, point):
        here = self.rooms().get(self.level, ())
        return next((room for room in here if rooms.contains(room, point)), None)

    def cancel(self):
        self.start = self._pressed = None
        self.corners = []
        self.update()

    def resizeEvent(self, _event):
        self._place_origin()

    def mousePressEvent(self, event):
        position = event.position()
        if event.button() == Qt.MiddleButton:
            self._pan_from = position
        elif event.button() == Qt.RightButton:
            if self.start is not None or self.corners:
                self.cancel()
            else:
                point = self.to_plan(position)
                found = self._opening_at(point)
                if found is None:
                    found = self._wall_at(point)
                self.picked.emit(found if found is not None else self._slab_at(point))
        elif event.button() == Qt.LeftButton and self.tool in openings.DEFAULTS:
            draft = self._draft(self.to_plan(position))
            if draft is not None:
                self.opening_placed.emit(draft)
            self.update()
        elif event.button() == Qt.LeftButton and self.tool == "room":
            point = self.to_plan(position)
            room = self.room_at(point)
            if room is None:
                self.refused.emit("Click inside a room: a space that walls close off.")
            else:
                self.name_asked.emit(room, point)
        elif event.button() == Qt.LeftButton and self.tool == "slab":
            self._add_corner(position)
        elif event.button() == Qt.LeftButton:
            point = self._snapped(position)
            if self.start is None:
                self.start = point
            elif dist(self.start, point) >= walls.MIN_LENGTH:
                start, self.start = self.start, point  # keep drawing from here
                self.wall_drawn.emit(start, point)
            self.update()

    def mouseMoveEvent(self, event):
        if self._pan_from is not None:
            self.origin += event.position() - self._pan_from
            self._pan_from = event.position()
        self.hover = self._snapped(event.position())
        self._pointer = self.to_plan(event.position())
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self._pan_from = None
        elif event.button() == Qt.LeftButton and self._pressed is not None:
            pressed, self._pressed = self._pressed, None
            if self._dragged(pressed, event.position()):
                self._finish(slabs.rectangle(self.corners[0], self._snapped(event.position())))

    def keyPressEvent(self, event):
        if self.corners and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._finish(tuple(self.corners))
        elif self.corners and event.key() == Qt.Key_Backspace:
            self.corners.pop()
            if not self.corners:
                self._pressed = None  # no corner left to drag from
            self.update()
        else:
            super().keyPressEvent(event)

    @staticmethod
    def _dragged(start: QPointF, end: QPointF) -> bool:
        return (end - start).manhattanLength() > SNAP_PIXELS

    def _closes(self, position: QPointF) -> bool:
        """True when a click here lands on the first corner and so ends the slab."""
        if len(self.corners) < 3:
            return False
        return (self.to_screen(self.corners[0]) - position).manhattanLength() <= SNAP_PIXELS

    def _add_corner(self, position):
        if self._closes(position):
            self._finish(tuple(self.corners))
            return
        point = self._snapped(position)
        if self.corners and dist(self.corners[-1], point) < slabs.MIN_SIDE:
            return  # the second click of a double click
        reason = slabs.problem([*self.corners, point], closed=False)
        if reason:
            self.refused.emit(f"Corner not added. {reason}")
            return
        if not self.corners:
            self._pressed = position
        self.corners.append(point)
        self.update()

    def _finish(self, outline):
        """Draw the slab, or say why not and keep the corners."""
        reason = slabs.problem(outline)
        if reason:
            self.refused.emit(f"Slab not drawn. {reason}")
            return
        self.cancel()
        self.slab_drawn.emit(outline)

    def leaveEvent(self, _event):
        self.hover = self._pointer = None
        self.update()

    def wheelEvent(self, event):
        anchor = event.position()
        before = self.to_plan(anchor)
        self.scale = min(400.0, max(5.0, self.scale * 1.0015 ** event.angleDelta().y()))
        self.origin += anchor - self.to_screen(before)
        self.update()

    def _wall_at(self, point):
        here = {w.id for w in self._walls_here()}
        for wall_id, outline in reversed(list(self._outlines().items())):
            if wall_id not in here:
                continue
            polygon = QPolygonF([QPointF(x, y) for x, y in outline])
            if polygon.containsPoint(QPointF(*point), Qt.OddEvenFill):
                return wall_id
        return None

    def _opening_at(self, point):
        project = self.history.project
        for opening in self._openings_here():
            wall = project.walls[opening.wall_id]
            if symbols.covers(wall, opening, point):
                return opening.id
        return None

    def _slab_at(self, point):
        for slab in reversed(list(self.history.project.slabs.values())):
            polygon = QPolygonF([QPointF(x, y) for x, y in slab.outline])
            if slab.level_id == self.level and polygon.containsPoint(QPointF(*point),
                                                                    Qt.OddEvenFill):
                return slab.id
        return None

    def _draft(self, point):
        """The door or window that a click here would place, or None away from walls."""
        wall_id = self._wall_at(point)
        if wall_id is None:
            return None
        size = self.sizes[self.tool]
        offset = openings.offset_at(self.history.project.walls[wall_id], point, size["width"])
        return openings.draft(self.history.project, wall_id, self.tool, offset, **size)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor("#ffffff"))
        self._paint_grid(painter)
        self._paint_rooms(painter)
        project = self.history.project
        for slab in project.slabs.values():
            if slab.level_id == self.level:
                color = "#d9822b" if slab.id == self.selected else "#8a96a3"
                painter.setPen(QPen(QColor(color), 1.5))
                painter.setBrush(QColor(138, 150, 163, 40))
                painter.drawPolygon(QPolygonF([self.to_screen(p) for p in slab.outline]))
        under = levels.below(project, self.level)
        outlined = self._outlines()
        if under:  # the level below, faintly, to line walls up
            painter.setPen(QPen(QColor("#b9c2cc"), 1, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            for wall in project.walls.values():
                if wall.level_id == under.id:
                    painter.drawPolygon(
                        QPolygonF([self.to_screen(p) for p in outlined[wall.id]]))
        for wall in self._walls_here():
            color = QColor("#d9822b" if wall.id == self.selected else "#4a5560")
            painter.setPen(QPen(color.darker(140), 1))
            painter.setBrush(color)
            painter.drawPolygon(QPolygonF([self.to_screen(p) for p in outlined[wall.id]]))
        for opening in self._openings_here():
            symbols.paint(painter, self.to_screen, project.walls[opening.wall_id], opening,
                          "#d9822b" if opening.id == self.selected else "#4a5560")
        self._paint_room_labels(painter)
        self._paint_north(painter)
        self._paint_preview(painter)
        slab_here = any(s.level_id == self.level for s in project.slabs.values())
        if not (self._walls_here() or slab_here or self.corners) and self.start is None:
            painter.setPen(QColor("#667"))
            painter.drawText(self.rect(), Qt.AlignCenter, EMPTY_HINTS[self.tool])

    def _paint_grid(self, painter):
        step = 1.0 if self.scale >= 12 else 5.0
        left, top = self.to_plan(QPointF(0, 0))
        right, bottom = self.to_plan(QPointF(self.width(), self.height()))
        painter.setPen(QPen(QColor("#e3e6ea"), 1))
        for i in range(ceil(left / step), floor(right / step) + 1):
            x = self.to_screen((i * step, 0)).x()
            painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        for i in range(ceil(bottom / step), floor(top / step) + 1):
            y = self.to_screen((0, i * step)).y()
            painter.drawLine(QPointF(0, y), QPointF(self.width(), y))

    def _paint_preview(self, painter):
        if self.hover is None or self.tool == "room":
            return
        if self.tool in openings.DEFAULTS:
            self._paint_opening_preview(painter)
            return
        painter.setPen(QPen(QColor("#2b7bd9"), 2, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        end = self.to_screen(self.hover)
        painter.drawEllipse(end, 4, 4)
        if self.tool == "slab":
            self._paint_slab_preview(painter, end)
        elif self.start is not None:
            painter.drawLine(self.to_screen(self.start), end)
            painter.drawText(end + QPointF(10, -10), f"{dist(self.start, self.hover):.2f} m")

    def _paint_slab_preview(self, painter, end):
        if not self.corners:
            return
        first = self.to_screen(self.corners[0])
        cursor = self.to_screen(self._pointer)
        if self._pressed is not None and self._dragged(self._pressed, cursor):
            painter.drawRect(QRectF(first, end).normalized())
            width, depth = (abs(self.hover[i] - self.corners[0][i]) for i in (0, 1))
            painter.drawText(end + QPointF(10, -10), f"{width:.2f} × {depth:.2f} m")
            return
        closing = self._closes(cursor)
        path = [self.to_screen(p) for p in self.corners]
        painter.drawPolyline(QPolygonF([*path, first if closing else end]))
        if closing:
            painter.drawEllipse(first, 7, 7)
        else:
            text = f"{dist(self.corners[-1], self.hover):.2f} m"
            painter.drawText(end + QPointF(10, -10), text)

    def _paint_opening_preview(self, painter):
        draft = None if self._pointer is None else self._draft(self._pointer)
        if draft is None:
            return
        project = self.history.project
        wall = project.walls[draft.wall_id]
        fits = openings.problem(wall, draft, openings.in_wall(project, wall.id)) is None
        symbols.paint(painter, self.to_screen, wall, draft, "#2b7bd9" if fits else "#c0392b")
