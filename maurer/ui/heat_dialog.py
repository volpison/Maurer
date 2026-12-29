# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The heat estimate: a few choices, a table of rooms and the curve of one of them."""

from datetime import date

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)

from maurer.core import thermal
from maurer.core.model import Project, Site
from maurer.geom import heat
from maurer.ui.day_curve import DayCurve
from maurer.ui.sunlight_dialog import room_text, table, with_progress

NOTE = ("A rough estimate to compare rooms and materials, not a thermal simulation. The same clear "
        "day repeats. All walls are of one material and colour, and so is the roof, which is taken "
        "as flat. Only direct sun is counted. Heat between rooms, wind, clouds, people and "
        "appliances are not.")
EMPTY = "There is no closed room yet. Close some walls into a room, then try again."
HEADERS = ["Room", "Level", "Lowest (°C)", "Highest (°C)", "Highest at", "Window sun (kWh)",
           "Wall sun (kWh)", "Roof sun (kWh)", "Heat stored (kWh)"]
# lowest, highest, wall choice, windows open, roof choice, wall colour, roof colour
DEFAULTS = (18.0, 30.0, 0, False, 0, 1, 1)


def _degrees(value: float) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(-40, 55)
    box.setDecimals(1)
    box.setSuffix(" °C")
    box.setKeyboardTracking(False)  # act on the finished number, not on its first digit
    box.setValue(value)
    return box


def _choice(texts, current: int) -> QComboBox:
    box = QComboBox()
    box.addItems(list(texts))
    box.setCurrentIndex(current)
    return box


class HeatDialog(QDialog):
    def __init__(self, project: Project, site: Site, day: date, choices=DEFAULTS, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Heat estimate")
        self.resize(980, 660)
        self.prepared = with_progress(
            "Heat estimate", "Following the sun into the rooms…", parent,
            lambda keep_going: heat.prepare(project, site, day, keep_going))
        self.cancelled = self.prepared is None
        if self.cancelled:
            return
        levels = {i: level.name for i, level in project.levels.items()}
        self.names = [(room_text(project, s.level_id, s.room), levels[s.level_id])
                      for s in self.prepared.rooms]

        low, high, walls, windows_open, roof, wall_colour, roof_colour = choices
        self.low, self.high = _degrees(low), _degrees(high)
        self.windows = _choice(
            [f"Closed ({thermal.AIR_CHANGES_CLOSED:g} air change per hour)",
             f"Open ({thermal.AIR_CHANGES_OPEN:g} air changes per hour)"], int(windows_open))
        self.walls = _choice([c.name for c in thermal.WALLS], walls)
        self.roof = _choice([c.name for c in thermal.ROOFS], roof)
        colours = [name for name, _absorbed in thermal.COLOURS]
        self.wall_colour = _choice(colours, wall_colour)
        self.roof_colour = _choice(colours, roof_colour)

        lines = []
        for widgets in ((("Outdoor lowest", self.low), ("highest", self.high),
                         ("Windows", self.windows)),
                        (("Walls", self.walls), ("Wall colour", self.wall_colour)),
                        (("Roof", self.roof), ("Roof colour", self.roof_colour))):
            line = QHBoxLayout()
            for text, widget in widgets:
                line.addWidget(QLabel(text))
                line.addWidget(widget)
            line.addStretch()
            lines.append(line)

        self.results = self._results()
        self.outside = heat.outdoors(*self.choices()[:2])
        self.table = table(HEADERS, self._rows())
        self.curve = DayCurve()
        note = QLabel(EMPTY if not self.names else NOTE)
        note.setWordWrap(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.Close).setAutoDefault(False)  # Enter ends typing only

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"A clear day like {day:%Y-%m-%d}, the date in the sun bar."))
        for line in lines:
            layout.addLayout(line)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.curve, 1)
        layout.addWidget(note)
        layout.addWidget(buttons)

        # Keep lowest <= highest by moving the other one along.
        self.low.valueChanged.connect(lambda v: self.high.value() < v and self.high.setValue(v))
        self.high.valueChanged.connect(lambda v: self.low.value() > v and self.low.setValue(v))
        for box in (self.low, self.high):
            box.valueChanged.connect(lambda _v: self._solve())
        for combo in (self.walls, self.windows, self.roof, self.wall_colour, self.roof_colour):
            combo.currentIndexChanged.connect(lambda _i: self._solve())
        self.table.currentCellChanged.connect(lambda row, *_: self._show(row))
        if self.names:
            self.table.selectRow(0)
            self._show(0)

    def choices(self) -> tuple:
        return (self.low.value(), self.high.value(), self.walls.currentIndex(),
                self.windows.currentIndex() == 1, self.roof.currentIndex(),
                self.wall_colour.currentIndex(), self.roof_colour.currentIndex())

    def _results(self) -> list:
        low, high, walls, windows_open, roof, wall_colour, roof_colour = self.choices()
        return heat.solve(self.prepared, low, high, thermal.WALLS[walls], windows_open,
                          thermal.ROOFS[roof], thermal.COLOURS[wall_colour][1],
                          thermal.COLOURS[roof_colour][1])

    def _rows(self) -> list:
        return [[name, level, f"{r.low:.1f}", f"{r.high:.1f}",
                 f"{r.high_at // 60:02d}:{r.high_at % 60:02d}", f"{r.sun:.1f}",
                 f"{r.through_walls:.1f}", f"{r.through_roof:.1f}", f"{r.stored:.1f}"]
                for (name, level), r in zip(self.names, self.results, strict=True)]

    def _solve(self):
        self.results = self._results()
        self.outside = heat.outdoors(*self.choices()[:2])
        for r, row in enumerate(self._rows()):
            for c, value in enumerate(row):
                self.table.item(r, c).setText(value)
        self._show(self.table.currentRow())

    def _show(self, row: int):
        if row >= 0:
            self.curve.show_room(self.names[row][0], self.results[row].temperatures, self.outside)
