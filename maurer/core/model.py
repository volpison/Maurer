# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The building. Lengths are in metres; elements refer to each other by ID."""

from dataclasses import dataclass, field

Point = tuple[float, float]


@dataclass(frozen=True)
class Level:
    id: int
    name: str
    elevation: float
    extra: dict = field(default_factory=dict)  # unknown file fields, written back


@dataclass(frozen=True)
class Wall:
    id: int
    level_id: int
    start: Point
    end: Point
    thickness: float
    height: float
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Opening:
    """A door or window cut into a wall."""

    id: int
    wall_id: int
    kind: str  # "door" or "window"
    offset: float  # from the wall start to the middle of the opening
    width: float
    height: float
    sill: float  # from the foot of the wall
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Slab:
    """A flat floor or roof. Its top is at the elevation of its level."""

    id: int
    level_id: int
    outline: tuple[Point, ...]  # the corners, in order; the sides do not cross
    thickness: float
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class RoomName:
    """A name pinned to a spot; it belongs to the room that holds the spot."""

    id: int
    level_id: int
    at: Point
    name: str
    extra: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Site:
    """Where the building stands and which way it faces."""

    latitude: float  # degrees, north is positive
    longitude: float  # degrees, east is positive
    utc_offset: float  # hours from UTC of the local clock
    north: float  # degrees clockwise from the top of the plan to true north
    extra: dict = field(default_factory=dict)


@dataclass
class Project:
    levels: dict[int, Level] = field(default_factory=lambda: {1: Level(1, "Ground floor", 0.0)})
    walls: dict[int, Wall] = field(default_factory=dict)
    next_id: int = 2
    extra: dict = field(default_factory=dict)
    building_extra: dict = field(default_factory=dict)
    openings: dict[int, Opening] = field(default_factory=dict)
    slabs: dict[int, Slab] = field(default_factory=dict)
    room_names: dict[int, RoomName] = field(default_factory=dict)
    site: Site | None = None

    def copy(self) -> "Project":
        # The elements are frozen, so copying the dicts is enough.
        return Project(dict(self.levels), dict(self.walls), self.next_id,
                       dict(self.extra), dict(self.building_extra), dict(self.openings),
                       dict(self.slabs), dict(self.room_names), self.site)
