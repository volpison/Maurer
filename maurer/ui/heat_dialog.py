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

NOTE = ("A rough estimate to compare rooms and wall materials, not a thermal simulation. The same "
        "clear day repeats. All walls are of one material. Sun on the roof and outer walls, heat "
        "between rooms, wind, clouds, people and appliances are not counted.")
EMPTY = "There is no closed room yet. Close some walls into a room, then try again."
HEADERS = ["Room", "Level", "Lowest (°C)", "Highest (°C)", "Highest at", "Sun heat (kWh)",
           "Heat stored (kWh)"]
DEFAULTS = (18.0, 30.0, 0, False)  # lowest, highest, wall choice, windows open


def _degrees(value: float) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setRange(-40, 55)
    box.setDecimals(1)
    box.setSuffix(" °C")
    box.setKeyboardTracking(False)  # act on the finished number, not on its first digit
    box.setValue(value)
    return box


class HeatDialog(QDialog):
    def __init__(self, project: Project, site: Site, day: date, choices=DEFAULTS, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Heat estimate")
        self.resize(860, 620)
        self.prepared = with_progress(
            "Heat estimate", "Following the sun into the rooms…", parent,
            lambda keep_going: heat.prepare(project, site, day, keep_going))
        self.cancelled = self.prepared is None
        if self.cancelled:
            return
        levels = {i: level.name for i, level in project.levels.items()}
        self.names = [(room_text(project, s.level_id, s.room), levels[s.level_id])
                      for s in self.prepared.rooms]

        low, high, walls, windows_open = choices
        self.low, self.high = _degrees(low), _degrees(high)
        self.walls = QComboBox()
        self.walls.addItems([c.name for c in thermal.WALLS])
        self.walls.setCurrentIndex(walls)
        self.windows = QComboBox()
        self.windows.addItems(
            [f"Closed ({thermal.AIR_CHANGES_CLOSED:g} air change per hour)",
             f"Open ({thermal.AIR_CHANGES_OPEN:g} air changes per hour)"])
        self.windows.setCurrentIndex(int(windows_open))

        first, second = QHBoxLayout(), QHBoxLayout()
        for row, widgets in ((first, (("Outdoor lowest", self.low), ("highest", self.high))),
                             (second, (("Walls", self.walls), ("Windows", self.windows)))):
            for text, widget in widgets:
                row.addWidget(QLabel(text))
                row.addWidget(widget)
            row.addStretch()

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
        layout.addLayout(first)
        layout.addLayout(second)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.curve, 1)
        layout.addWidget(note)
        layout.addWidget(buttons)

        # Keep lowest <= highest by moving the other one along.
        self.low.valueChanged.connect(lambda v: self.high.value() < v and self.high.setValue(v))
        self.high.valueChanged.connect(lambda v: self.low.value() > v and self.low.setValue(v))
        for box in (self.low, self.high):
            box.valueChanged.connect(lambda _v: self._solve())
        for combo in (self.walls, self.windows):
            combo.currentIndexChanged.connect(lambda _i: self._solve())
        self.table.currentCellChanged.connect(lambda row, *_: self._show(row))
        if self.names:
            self.table.selectRow(0)
            self._show(0)

    def choices(self) -> tuple:
        return (self.low.value(), self.high.value(), self.walls.currentIndex(),
                self.windows.currentIndex() == 1)

    def _results(self) -> list:
        low, high, walls, windows_open = self.choices()
        return heat.solve(self.prepared, low, high, thermal.WALLS[walls], windows_open)

    def _rows(self) -> list:
        return [[name, level, f"{r.low:.1f}", f"{r.high:.1f}",
                 f"{r.high_at // 60:02d}:{r.high_at % 60:02d}", f"{r.sun:.1f}", f"{r.stored:.1f}"]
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
