# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The table of sunlight through the windows."""

from calendar import month_abbr
from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
)

from maurer.core import room_names, sun
from maurer.core.model import Project, Site
from maurer.geom import sunlight

NOTE = ("Direct sun through the open window spaces under a clear sky. Clouds, glass, the light "
        "of the sky and reflections are not counted. Use it to compare windows, rooms and seasons.")
SPARE = 24  # pixels added to each column of text


def _room_text(project: Project, window: sunlight.Window) -> str:
    named = room_names.inside(project, window.level_id, window.room)
    return named[0].name if named else f"Room of {window.room.area:.2f} m²"


def _table(headers, rows) -> QTableWidget:
    table = QTableWidget(len(rows), len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.verticalHeader().hide()
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem(value)
            if value[:1].isdigit():
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(r, c, item)
    # The user can drag the column edges. Text columns start wider than the text, because some
    # styles (Windows 11) pad the cells more than Qt's own measure and would cut it off.
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    table.resizeColumnsToContents()
    for column in range(table.columnCount()):
        if rows and not rows[0][column][:1].isdigit():  # numbers have room under their header
            table.setColumnWidth(column, table.columnWidth(column) + SPARE)
    return table


class SunlightDialog(QDialog):
    window_chosen = Signal(int)  # the id of the window of the chosen row

    def __init__(self, project: Project, site: Site, day: date, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sunlight through windows")
        self.resize(820, 420)
        seen, others = sunlight.windows(project)
        days = [day, *sunlight.through_the_year(day.year)]
        results = sunlight.study(project, site, seen, days)
        levels = {i: level.name for i, level in project.levels.items()}

        by_window = [[_room_text(project, w), levels[w.level_id],
                      sun.compass(sunlight.bearing(w, site.north)).title(), f"{w.area:.2f}",
                      f"{row[0].hours:.1f}", f"{row[0].energy:.1f}"]
                     for w, row in zip(seen, results, strict=True)]
        self.day_table = _table(
            ["Room", "Level", "Faces", "Area (m²)", "Hours in sun", "Energy (kWh)"], by_window)
        self.day_table.currentCellChanged.connect(
            lambda row, *_: row >= 0 and self.window_chosen.emit(seen[row].id))

        totals = {}  # one row for each room
        for w, row in zip(seen, results, strict=True):
            total = totals.setdefault((w.level_id, w.room), [_room_text(project, w)] + [0.0] * 12)
            for month in range(12):
                total[month + 1] += row[month + 1].energy
        by_room = [[name, levels[level], *(f"{v:.1f}" for v in months)]
                   for (level, _room), (name, *months) in totals.items()]
        self.year_table = _table(["Room", "Level", *month_abbr[1:]], by_room)

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        tabs.addTab(self.day_table, f"Windows on {day:%Y-%m-%d}")
        tabs.addTab(self.year_table, f"Rooms through {day.year} (kWh on the 21st)")
        layout.addWidget(tabs)
        notes = [NOTE]
        if not seen:
            notes.insert(0, "There is no window on an outside wall of a closed room yet.")
        if others:
            notes.insert(0, f"Windows left out, not between a room and the outdoors: {others}.")
        self.note = QLabel("\n".join(notes))
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
