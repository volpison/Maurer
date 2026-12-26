# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""How doors and windows look on the plan."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF

from maurer.core.openings import centre
from maurer.geom.solids import footprint, span


def _piece(wall, opening):
    return span(wall, opening.offset - opening.width / 2, opening.offset + opening.width / 2)


def covers(wall, opening, point) -> bool:
    polygon = QPolygonF([QPointF(x, y) for x, y in footprint(_piece(wall, opening))])
    return polygon.containsPoint(QPointF(*point), Qt.OddEvenFill)


def paint(painter, to_screen, wall, opening, color):
    corners = [to_screen(p) for p in footprint(_piece(wall, opening))]
    painter.setPen(QPen(QColor(color), 1.5))
    painter.setBrush(QColor("#ffffff"))
    painter.drawPolygon(QPolygonF(corners))
    if opening.kind == "window":
        painter.drawLine((corners[0] + corners[3]) / 2, (corners[1] + corners[2]) / 2)
        return
    # Door: a leaf hinged at the side nearer the wall start, and its swing.
    hinge = centre(wall, opening.offset - opening.width / 2)
    closed = centre(wall, opening.offset + opening.width / 2)
    tip = (hinge[0] - (closed[1] - hinge[1]), hinge[1] + (closed[0] - hinge[0]))
    swing = QPainterPath(to_screen(closed))
    bulge = (closed[0] + tip[0] - hinge[0], closed[1] + tip[1] - hinge[1])
    k = 0.5523  # a Bezier curve that draws a quarter circle
    swing.cubicTo(to_screen([closed[i] + (bulge[i] - closed[i]) * k for i in (0, 1)]),
                  to_screen([tip[i] + (bulge[i] - tip[i]) * k for i in (0, 1)]),
                  to_screen(tip))
    painter.drawLine(to_screen(hinge), to_screen(tip))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(swing)
