# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""A rough daily temperature for one room. A comparison tool, not a thermal simulation.

The whole room is one temperature. Over each step it gains the sun that came through its
windows and, when asked, on its outer walls and roof, and exchanges heat with outdoors; what is left over warms or cools its walls, floor
and air together. The same day repeats until it settles.

Wall and roof values are from ABNT NBR 15220; docs/technical/decisions.md gives the sources.
"""

from dataclasses import dataclass
from math import cos, exp, pi


@dataclass(frozen=True)
class Construction:
    name: str
    u: float  # W/(m2.K), from the air on one side to the air on the other
    capacity: float  # kJ/(m2.K), the whole thickness of the wall


BRICK = Construction("Brick (hollow ceramic, rendered, 14 cm)", 2.48, 159)
CONCRETE = Construction("Solid concrete, 10 cm", 4.40, 240)
LIGHTWEIGHT = Construction("Lightweight (two plasterboards and an air gap)", 2.33, 16)
WALLS = (BRICK, CONCRETE, LIGHTWEIGHT)

TILES_WOOD = Construction("Clay tiles with a wooden ceiling", 2.00, 32)
TILES_SLAB = Construction("Clay tiles over a 12 cm beam-and-block slab", 1.92, 113)
FIBRE_CEMENT = Construction("Fibre-cement sheets, no ceiling", 4.60, 11)
ROOFS = (TILES_WOOD, TILES_SLAB, FIBRE_CEMENT)

# Share of the sun an outer surface absorbs, by its colour.
COLOURS = (("Light", 0.3), ("Medium", 0.5), ("Dark", 0.7))
OUTSIDE_RESISTANCE = 0.04  # (m2.K)/W, between an outer surface and the air

GLASS_U = 5.78  # W/(m2.K): one 3 mm pane
GLASS_SOLAR_FACTOR = 0.87  # share of the sun's heat that the same pane lets in
FLOOR_CAPACITY = 120  # kJ/(m2.K): the top 5 cm of a concrete floor
AIR_CAPACITY = 1.21  # kJ/(m3.K)
AIR_CHANGES_CLOSED = 1.0  # per hour; an assumption
AIR_CHANGES_OPEN = 5.0  # per hour; an assumption

COLDEST, WARMEST = 6 * 60, 15 * 60  # minutes after midnight


def outdoor(minute: float, low: float, high: float) -> float:
    """The outdoor temperature: a smooth rise to mid-afternoon, a slower fall overnight."""
    if COLDEST <= minute <= WARMEST:
        share = (1 - cos(pi * (minute - COLDEST) / (WARMEST - COLDEST))) / 2
    else:
        falling = 24 * 60 - (WARMEST - COLDEST)
        share = (1 + cos(pi * ((minute - WARMEST) % (24 * 60)) / falling)) / 2
    return low + (high - low) * share


def settled_day(gains, outside, loss: float, capacity: float, seconds: float) -> list[float]:
    """The room temperature at the end of each step, once every day is like the last.

    gains (W) and outside (degrees C) hold one value per step; loss is in W/K and must be
    positive, capacity is in J/K.
    """
    keep = exp(-loss * seconds / capacity)  # how much of a difference survives one step

    def run(temperature):
        found = []
        for gain, out in zip(gains, outside, strict=True):
            target = out + gain / loss
            temperature = target + (temperature - target) * keep
            found.append(temperature)
        return found

    # A day turns a starting temperature T into T * keep**steps + (the result from zero).
    start = run(0.0)[-1] / (1 - keep ** len(gains))
    return run(start)
