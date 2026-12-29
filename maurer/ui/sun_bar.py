# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The date and time of the sun study. They are not saved in the project."""

from datetime import datetime

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import QDateEdit, QLabel, QSlider, QToolBar

STEP = 5  # minutes


class SunBar(QToolBar):
    changed = Signal()
    report_asked = Signal()
    heat_asked = Signal()

    def __init__(self):
        super().__init__()
        self.setMovable(False)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        self.time = QSlider(Qt.Horizontal)
        self.time.setRange(0, 24 * 60 // STEP - 1)
        self.time.setPageStep(60 // STEP)
        self.time.setValue(12 * 60 // STEP)
        self.time.setFixedWidth(280)
        self.clock = QLabel()
        self.info = QLabel()
        for widget in (QLabel(" Date "), self.date, QLabel("  Time "), self.time,
                       self.clock, self.info):
            self.addWidget(widget)
        self.addSeparator()
        self.addAction("Sunlight through windows…").triggered.connect(
            lambda _checked=False: self.report_asked.emit())
        self.addAction("Heat estimate…").triggered.connect(
            lambda _checked=False: self.heat_asked.emit())
        self.date.dateChanged.connect(lambda _date: self._moved())
        self.time.valueChanged.connect(lambda _value: self._moved())
        self._show_clock()

    def moment(self) -> datetime:
        day = self.date.date()
        return datetime(day.year(), day.month(), day.day(),  # noqa: DTZ001 (the site's clock)
                        *divmod(self.time.value() * STEP, 60))

    def _show_clock(self):
        self.clock.setText(f" {self.moment():%H:%M}   ")

    def _moved(self):
        self._show_clock()
        self.changed.emit()
