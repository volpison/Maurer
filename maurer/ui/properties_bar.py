# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The toolbar with the sizes of the selected or next element."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDoubleSpinBox, QLabel, QToolBar

FIELDS = {"wall": ("thickness", "height"), "door": ("width", "height"),
          "window": ("width", "height", "sill"), "slab": ("thickness",), "room": ()}
LIMITS = {"thickness": (0.05, 1.0), "width": (0.3, 6.0), "height": (0.3, 10.0),
          "sill": (0.0, 5.0)}


class PropertiesBar(QToolBar):
    changed = Signal(str, float)  # field name, new value in metres

    def __init__(self):
        super().__init__()
        self.setMovable(False)
        self.title = QLabel()
        self.title.setMinimumWidth(130)
        self.addWidget(self.title)
        self.spins = {}
        self._actions = {}
        for name, (low, high) in LIMITS.items():
            spin = QDoubleSpinBox()
            spin.setRange(low, high)
            spin.setSingleStep(0.05)
            spin.setSuffix(" m")
            spin.setKeyboardTracking(False)
            spin.valueChanged.connect(lambda value, n=name: self.changed.emit(n, value))
            label = self.addWidget(QLabel(f"  {name.title()} "))
            self._actions[name] = (label, self.addWidget(spin))
            self.spins[name] = spin

    def commit(self):
        """Apply a size that is still being typed, as pressing Enter would."""
        for spin in self.spins.values():
            if spin.hasFocus():
                spin.interpretText()

    def show_element(self, title: str, kind: str, values: dict):
        """Show the fields of one kind of element without reporting a change."""
        self.title.setText(f" {title}")
        for name, actions in self._actions.items():
            for action in actions:
                action.setVisible(name in FIELDS[kind])
            if name in FIELDS[kind]:
                self.spins[name].blockSignals(True)
                low, high = LIMITS[name]  # widened so a loaded size is never shown clamped
                self.spins[name].setDecimals(2 if round(values[name], 2) == values[name] else 3)
                self.spins[name].setRange(min(low, values[name]), max(high, values[name]))
                self.spins[name].setValue(values[name])
                self.spins[name].blockSignals(False)
