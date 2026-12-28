# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Rules for the location of a building."""

from maurer.core.model import Site

# The smallest and largest value of each field.
LIMITS = {
    "latitude": (-90.0, 90.0),
    "longitude": (-180.0, 180.0),
    "utc_offset": (-12.0, 14.0),
    "north": (0.0, 360.0),
}


def possible(site: Site) -> bool:
    return all(low <= getattr(site, name) <= high for name, (low, high) in LIMITS.items())
