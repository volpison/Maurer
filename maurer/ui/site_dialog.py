# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Asks where the building stands."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel

from maurer.core import site as site_rules
from maurer.core.model import Site

_FIELDS = {  # label, decimals, step, suffix
    "latitude": ("Latitude (south is negative)", 4, 1.0, "°"),
    "longitude": ("Longitude (west is negative)", 4, 1.0, "°"),
    "utc_offset": ("Time zone (hours from UTC)", 2, 1.0, " h"),
    "north": ("North (clockwise from the top of the plan)", 1, 5.0, "°"),
}


class SiteDialog(QDialog):
    def __init__(self, site: Site | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Location and north")
        self._site = site
        layout = QFormLayout(self)
        self.boxes = {}
        for name, (label, decimals, step, suffix) in _FIELDS.items():
            box = QDoubleSpinBox()
            box.setDecimals(decimals)
            box.setRange(*site_rules.LIMITS[name])
            box.setSingleStep(step)
            box.setSuffix(suffix)
            box.setValue(getattr(site, name) if site else 0.0)
            self.boxes[name] = box
            layout.addRow(label, box)
        layout.addRow(QLabel("Used to work out where the sun is. Summer time is not applied."))
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def site(self) -> Site:
        values = {name: box.value() for name, box in self.boxes.items()}
        # Values the boxes only round are kept as they were.
        for name, box in self.boxes.items():
            if self._site and round(getattr(self._site, name), box.decimals()) == values[name]:
                values[name] = getattr(self._site, name)
        return Site(**values, extra=self._site.extra if self._site else {})
