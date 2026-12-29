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
    QProgressDialog,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
)

from maurer.core import room_names, rooms, sun
from maurer.core.model import Project, Site
from maurer.geom import sunlight

NOTE = ("Direct sun through the open window spaces under a clear sky. Clouds, glass, the light "
        "of the sky and reflections are not counted. Use it to compare windows, rooms and seasons.")
SPARE = 24  # pixels added to each column of text


def room_text(project: Project, level_id: int, room: rooms.Room) -> str:
    named = room_names.inside(project, level_id, room)
    return named[0].name if named else f"Room of {room.area:.2f} m²"


def _is_number(value: str) -> bool:
    return value.lstrip("-")[:1].isdigit()


def table(headers, rows) -> QTableWidget:
    table = QTableWidget(len(rows), len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.verticalHeader().hide()
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            item = QTableWidgetItem(value)
            if _is_number(value):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(r, c, item)
    # The user can drag the column edges. Text columns start wider than the text, because some
    # styles (Windows 11) pad the cells more than Qt's own measure and would cut it off.
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    table.resizeColumnsToContents()
    for column in range(table.columnCount()):
        if rows and not _is_number(rows[0][column]):  # numbers have room under their header
            table.setColumnWidth(column, table.columnWidth(column) + SPARE)
    return table


def with_progress(title: str, text: str, parent, work):
    """work(keep_going) behind a progress bar with Cancel; its result is None when cancelled."""
    progress = QProgressDialog(text, "Cancel", 0, 1, parent)
    progress.setWindowTitle(title)
    progress.setWindowModality(Qt.WindowModal)  # keeps the project still while it works
    progress.setMinimumDuration(500)  # quick studies show no bar at all
    progress.setAutoReset(False)  # a reset at the last step would forget a Cancel click

    def keep_going(done, total):
        progress.setMaximum(total)
        progress.setValue(done)  # also lets the window breathe and take the Cancel click
        return not progress.wasCanceled()

    try:
        return work(keep_going)
    finally:
        progress.close()
        progress.deleteLater()


class SunlightDialog(QDialog):
    window_chosen = Signal(int)  # the id of the window of the chosen row

    def __init__(self, project: Project, site: Site, day: date, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sunlight through windows")
        self.resize(820, 420)
        seen, others = sunlight.windows(project)
        days = [day, *sunlight.through_the_year(day.year)]
        results = with_progress(
            "Sunlight through windows", "Working out the sunlight…", parent,
            lambda keep_going: sunlight.study(project, site, seen, days, keep_going))
        self.cancelled = results is None
        if self.cancelled:
            return
        levels = {i: level.name for i, level in project.levels.items()}

        by_window = [[room_text(project, w.level_id, w.room), levels[w.level_id],
                      sun.compass(sunlight.bearing(w, site.north)).title(), f"{w.area:.2f}",
                      f"{row[0].hours:.1f}", f"{row[0].energy:.1f}"]
                     for w, row in zip(seen, results, strict=True)]
        self.day_table = table(
            ["Room", "Level", "Faces", "Area (m²)", "Hours in sun", "Energy (kWh)"], by_window)
        self.day_table.currentCellChanged.connect(
            lambda row, *_: row >= 0 and self.window_chosen.emit(seen[row].id))

        # A row for every room, also those no sun can enter through a window.
        totals = {}
        for level in levels:
            for room in rooms.find([w for w in project.walls.values() if w.level_id == level]):
                totals[level, room] = [0.0] * 12
        for w, row in zip(seen, results, strict=True):
            for month in range(12):
                totals[w.level_id, w.room][month] += row[month + 1].energy
        by_room = [[room_text(project, level, room), levels[level], *(f"{v:.1f}" for v in months)]
                   for (level, room), months in totals.items()]
        self.year_table = table(["Room", "Level", *month_abbr[1:]], by_room)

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
