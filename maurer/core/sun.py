# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Where the sun is, from the formulas of NOAA's solar calculator (after Jean Meeus).

The height above the horizon is geometric: the bending of light by the air is left out.
"""

from datetime import datetime, timedelta
from math import acos, asin, atan2, cos, degrees, radians, sin, tan

from maurer.core.model import Site

_J2000 = datetime(2000, 1, 1, 12)  # noqa: DTZ001 (all times here are naive)
_COMPASS = ("north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest")


def position(site: Site, local: datetime) -> tuple[float, float]:
    """Azimuth (degrees clockwise from true north) and height above the horizon, in degrees."""
    utc = local - timedelta(hours=site.utc_offset)
    century = (utc - _J2000).total_seconds() / 86400 / 36525
    mean_longitude = radians((280.46646 + century * (36000.76983 + century * 0.0003032)) % 360)
    anomaly = radians(357.52911 + century * (35999.05029 - 0.0001537 * century))
    eccentricity = 0.016708634 - century * (0.000042037 + 0.0000001267 * century)
    centre = (sin(anomaly) * (1.914602 - century * (0.004817 + 0.000014 * century))
              + sin(2 * anomaly) * (0.019993 - 0.000101 * century)
              + sin(3 * anomaly) * 0.000289)
    node = radians(125.04 - 1934.136 * century)
    longitude = mean_longitude + radians(centre - 0.00569 - 0.00478 * sin(node))
    seconds = 21.448 - century * (46.815 + century * (0.00059 - century * 0.001813))
    tilt = radians(23 + (26 + seconds / 60) / 60 + 0.00256 * cos(node))
    declination = asin(sin(tilt) * sin(longitude))
    half = tan(tilt / 2) ** 2
    # How far the sundial runs ahead of the clock, in minutes.
    ahead = 4 * degrees(
        half * sin(2 * mean_longitude) - 2 * eccentricity * sin(anomaly)
        + 4 * eccentricity * half * sin(anomaly) * cos(2 * mean_longitude)
        - 0.5 * half**2 * sin(4 * mean_longitude)
        - 1.25 * eccentricity**2 * sin(2 * anomaly))
    minutes = utc.hour * 60 + utc.minute + utc.second / 60
    hour_angle = radians(((minutes + ahead + 4 * site.longitude) % 1440) / 4 - 180)
    latitude = radians(site.latitude)
    up = (sin(latitude) * sin(declination)
          + cos(latitude) * cos(declination) * cos(hour_angle))
    azimuth = atan2(sin(hour_angle),
                    cos(hour_angle) * sin(latitude) - tan(declination) * cos(latitude))
    return (degrees(azimuth) + 180) % 360, 90 - degrees(acos(max(-1.0, min(1.0, up))))


def direct_normal(height: float) -> float:
    """Power of the direct sun on a surface facing it, in W/m², under a clear sky.

    A rough textbook model: Meinel's formula with the air mass of Kasten and Young.
    """
    if height <= 0:
        return 0.0
    air_mass = 1 / (sin(radians(height)) + 0.50572 * (height + 6.07995) ** -1.6364)
    return 1353 * 0.7 ** (air_mass**0.678)


def direction(azimuth: float, height: float, north: float) -> tuple[float, float, float]:
    """The unit vector towards the sun in the axes of the plan, z up."""
    bearing, rise = radians(azimuth + north), radians(height)
    return cos(rise) * sin(bearing), cos(rise) * cos(bearing), sin(rise)


def compass(azimuth: float) -> str:
    return _COMPASS[int((azimuth + 22.5) // 45) % 8]
