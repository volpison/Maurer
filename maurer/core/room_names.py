# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Names given to rooms.

Rooms are not saved, so a name is pinned to a spot and belongs to whichever room holds it.
"""

from dataclasses import replace

from maurer.core import rooms
from maurer.core.model import Point, Project, RoomName

MAX_LENGTH = 60


def clean(name: str) -> str:
    """The name as it is kept: no spaces around it, and not too long."""
    return name.strip()[:MAX_LENGTH].rstrip()


def inside(project: Project, level_id: int, room: rooms.Room) -> list[RoomName]:
    """The names pinned in this room, oldest first. The first one is shown."""
    return sorted((n for n in project.room_names.values()
                   if n.level_id == level_id and rooms.contains(room, n.at)),
                  key=lambda n: n.id)


def give(project: Project, level_id: int, room: rooms.Room, at: Point, name: str) -> None:
    """Name the room, replacing any names it had. An empty name removes them."""
    found = inside(project, level_id, room)
    name = clean(name)
    for extra in found[1 if name else 0:]:
        del project.room_names[extra.id]
    if not name:
        return
    if found:
        project.room_names[found[0].id] = replace(found[0], name=name)
    else:
        project.room_names[project.next_id] = RoomName(project.next_id, level_id, at, name)
        project.next_id += 1
