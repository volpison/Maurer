# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The toolbar that chooses, adds and removes levels."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLabel, QToolBar

from maurer.core import levels


class LevelBar(QToolBar):
    chosen = Signal(int)  # level ID
    add_asked = Signal()
    remove_asked = Signal()
    elevation_changed = Signal(float)

    def __init__(self):
        super().__init__()
        self.setMovable(False)
        self.addWidget(QLabel(" Level "))
        self.combo = QComboBox()
        self.combo.setMinimumWidth(120)
        self.combo.activated.connect(lambda i: self.chosen.emit(self.combo.itemData(i)))
        self.addWidget(self.combo)
        self.addWidget(QLabel("  Elevation "))
        self.elevation = QDoubleSpinBox()
        self.elevation.setRange(-100.0, 1000.0)
        self.elevation.setSuffix(" m")
        self.elevation.setSingleStep(0.05)
        self.elevation.setKeyboardTracking(False)
        self.elevation.valueChanged.connect(self.elevation_changed.emit)
        self.addWidget(self.elevation)
        self.addAction("Add level").triggered.connect(lambda _checked=False: self.add_asked.emit())
        self.addAction("Delete level").triggered.connect(
            lambda _checked=False: self.remove_asked.emit())

    def commit(self):
        if self.elevation.hasFocus():
            self.elevation.interpretText()

    def show_levels(self, project, current: int):
        """Fill in the list without reporting a change."""
        self.combo.clear()
        for level in levels.ordered(project):
            self.combo.addItem(level.name, level.id)
        self.combo.setCurrentIndex(self.combo.findData(current))
        value = project.levels[current].elevation
        self.elevation.blockSignals(True)
        self.elevation.setDecimals(2 if round(value, 2) == value else 3)
        self.elevation.setRange(min(-100.0, value), max(1000.0, value))
        self.elevation.setValue(value)
        self.elevation.blockSignals(False)
