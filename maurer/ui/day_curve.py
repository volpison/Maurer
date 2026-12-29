# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The temperature of one room over the day, beside the outdoor temperature."""

from math import ceil, floor

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPolygonF
from PySide6.QtWidgets import QToolTip, QWidget

from maurer.geom import sunlight

LEFT, RIGHT, TOP, BOTTOM = 56, 16, 30, 26  # room for the labels, in pixels
DAY = 24 * 60


class DayCurve(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self.name, self.room, self.outside = "", [], []
        self.pointed = None  # steps after midnight under the mouse, 0 to len(room)

    def show_room(self, name: str, room, outside):
        """room holds the temperature at the end of each step, outside at its middle."""
        self.name, self.room, self.outside = name, list(room), list(outside)
        self.pointed = None
        self.update()

    def _plot(self) -> QRectF:
        return QRectF(LEFT, TOP, self.width() - LEFT - RIGHT, self.height() - TOP - BOTTOM)

    def paintEvent(self, _event):
        if not self.room:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        palette, plot = self.palette(), self._plot()
        ink = palette.color(QPalette.Text)
        grid = QColor(ink)
        grid.setAlpha(40)
        quiet = QColor(ink)
        quiet.setAlpha(150)
        dark = palette.color(QPalette.Base).lightness() < 128
        line = QColor("#3987e5" if dark else "#2a78d6")

        every = [*self.room, *self.outside]
        for step in (2, 5, 10, 20, 50):
            low = floor(min(every) / step) * step
            high = max(ceil(max(every) / step) * step, low + step)
            if plot.height() * step / (high - low) >= 18:  # labels would not touch
                break

        def at(minute, value):
            return QPointF(plot.left() + plot.width() * minute / DAY,
                           plot.bottom() - plot.height() * (value - low) / (high - low))

        for value in range(low, high + 1, step):
            y = at(0, value).y()
            painter.setPen(QPen(grid, 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(quiet)
            painter.drawText(QRectF(0, y - 9, LEFT - 6, 18), Qt.AlignRight | Qt.AlignVCenter,
                             f"{value} °C")
        for hour in range(0, 25, 3):
            x = at(hour * 60, low).x()
            painter.setPen(quiet)
            painter.drawText(QRectF(x - 24, plot.bottom() + 4, 48, 18), Qt.AlignHCenter,
                             f"{hour:02d}h")

        # The day repeats, so midnight takes the value that the day ends with.
        inside = [at(0, self.room[-1])]
        inside += [at((i + 1) * sunlight.STEP, v) for i, v in enumerate(self.room)]
        outdoor = [at((i + 0.5) * sunlight.STEP, v) for i, v in enumerate(self.outside)]
        painter.setPen(QPen(quiet, 2, Qt.DashLine))
        painter.drawPolyline(QPolygonF(outdoor))
        painter.setPen(QPen(line, 2))
        painter.drawPolyline(QPolygonF(inside))

        # Legend, above the plot.
        x = plot.left()
        metrics = painter.fontMetrics()
        spare = plot.width() - metrics.horizontalAdvance("Outdoors") - 80  # for both keys
        name = metrics.elidedText(self.name, Qt.ElideRight, int(max(spare, 0)))
        for text, pen in ((name, QPen(line, 2)), ("Outdoors", QPen(quiet, 2, Qt.DashLine))):
            painter.setPen(pen)
            painter.drawLine(QPointF(x, 14), QPointF(x + 22, 14))
            painter.setPen(ink)
            wide = metrics.horizontalAdvance(text)
            painter.drawText(QPointF(x + 28, 19), text)
            x += wide + 52

        if self.pointed is not None:
            minute = self.pointed * sunlight.STEP
            painter.setPen(QPen(quiet, 1))
            painter.drawLine(at(minute, low), at(minute, high))
            painter.setPen(QPen(palette.color(QPalette.Base), 2))
            painter.setBrush(line)
            painter.drawEllipse(at(minute, self.room[self.pointed - 1]), 5, 5)

    def mouseMoveEvent(self, event):
        plot = self._plot()
        if not self.room or not plot.contains(event.position()):
            self.leaveEvent(event)
            return
        share = (event.position().x() - plot.left()) / plot.width()
        self.pointed = min(max(round(share * len(self.room)), 0), len(self.room))
        i = self.pointed - 1  # -1 at the left edge: midnight is where the last step ends
        minute = self.pointed * sunlight.STEP % DAY
        outdoor = (self.outside[i] + self.outside[(i + 1) % len(self.outside)]) / 2
        QToolTip.showText(event.globalPosition().toPoint(),
                          f"{minute // 60:02d}:{minute % 60:02d}\nRoom {self.room[i]:.1f} °C\n"
                          f"Outdoors {outdoor:.1f} °C", self)
        self.update()

    def leaveEvent(self, _event):
        self.pointed = None
        QToolTip.hideText()
        self.update()
