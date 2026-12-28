# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""The .maurer file format. See docs/technical/file-format.md."""

import hashlib
import json
import math
import os
import uuid
from pathlib import Path

from maurer.core import openings as opening_rules
from maurer.core import site as site_rules
from maurer.core import slabs as slab_rules
from maurer.core.model import Level, Opening, Project, RoomName, Site, Slab, Wall

FILE_TYPE = "maurer-project"
SCHEMA_VERSION = 6

_ROOT = {"file_type", "schema_version", "min_reader_version", "building"}
_BUILDING = {"next_id", "levels", "walls", "openings", "slabs", "room_names", "site"}
_LEVEL = {"id", "name", "elevation"}
_WALL = {"id", "level_id", "start", "end", "thickness", "height"}
_OPENING = {"id", "wall_id", "kind", "offset", "width", "height", "sill"}
_SLAB = {"id", "level_id", "outline", "thickness"}
_ROOM_NAME = {"id", "level_id", "at", "name"}
_SITE = set(site_rules.LIMITS)


class ProjectFileError(Exception):
    """A message meant for the user."""


def _unknown(data: dict, known: set) -> dict:
    return {key: value for key, value in data.items() if key not in known}


def _number(value) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _from_1_to_2(data: dict) -> dict:
    """Version 2 added doors and windows."""
    return {**data, "schema_version": 2, "building": {"openings": [], **data["building"]}}


def _from_2_to_3(data: dict) -> dict:
    """Version 3 added slabs."""
    return {**data, "schema_version": 3, "building": {"slabs": [], **data["building"]}}


def _outlined(item) -> dict:
    """A slab of two opposite corners, as version 3 wrote it, with an outline instead."""
    if not isinstance(item, dict):
        raise TypeError("a slab is not an object")
    kept = {key: value for key, value in item.items() if key not in ("start", "end")}
    (x0, y0), (x1, y1) = item["start"], item["end"]
    kept["outline"] = [list(p) for p in slab_rules.rectangle((x0, y0), (x1, y1))]
    return kept


def _from_3_to_4(data: dict) -> dict:
    """Version 4 gave slabs any outline, in place of two opposite corners."""
    slabs = [_outlined(item) for item in data["building"]["slabs"]]
    return {**data, "schema_version": 4, "building": {**data["building"], "slabs": slabs}}


def _from_4_to_5(data: dict) -> dict:
    """Version 5 added room names."""
    return {**data, "schema_version": 5, "building": {"room_names": [], **data["building"]}}


def _from_5_to_6(data: dict) -> dict:
    """Version 6 added the location."""
    return {**data, "schema_version": 6, "building": {"site": None, **data["building"]}}


_MIGRATIONS = {1: _from_1_to_2, 2: _from_2_to_3, 3: _from_3_to_4, 4: _from_4_to_5,
               5: _from_5_to_6}


def _needed_reader(project: Project) -> int:
    """The oldest version that would not misread this building."""
    if project.slabs:
        return 4  # 0.3 knows only rectangular slabs
    if len(project.levels) > 1:
        return 3  # 0.2 draws all levels on one plan
    return 2 if project.openings else 1


def _new_id(number: int, *collections) -> None:
    """IDs are unique across all elements: selection and references rely on it."""
    if any(number in collection for collection in collections):
        raise ValueError("duplicate ID")


class NewerFileError(ProjectFileError):
    """The file is fine, but this Maurer is too old for it."""


def to_dict(project: Project) -> dict:
    levels = [{**lv.extra, "id": lv.id, "name": lv.name, "elevation": lv.elevation}
              for lv in project.levels.values()]
    walls = [{**w.extra, "id": w.id, "level_id": w.level_id, "start": list(w.start),
              "end": list(w.end), "thickness": w.thickness, "height": w.height}
             for w in project.walls.values()]
    openings = [{**o.extra, "id": o.id, "wall_id": o.wall_id, "kind": o.kind, "offset": o.offset,
                 "width": o.width, "height": o.height, "sill": o.sill}
                for o in project.openings.values()]
    slabs = [{**s.extra, "id": s.id, "level_id": s.level_id,
              "outline": [list(p) for p in s.outline], "thickness": s.thickness}
             for s in project.slabs.values()]
    # Older versions keep these untouched without showing them, so they ask for no newer reader.
    room_names = [{**n.extra, "id": n.id, "level_id": n.level_id, "at": list(n.at),
                   "name": n.name} for n in project.room_names.values()]
    found = project.site
    site = None if found is None else {
        **found.extra, **{name: getattr(found, name) for name in site_rules.LIMITS}}
    return {
        **project.extra,
        "file_type": FILE_TYPE,
        "schema_version": max(SCHEMA_VERSION, project.extra.get("schema_version", 0)),
        # A newer Maurer may have asked for a higher floor for reasons unknown here.
        "min_reader_version": max(_needed_reader(project),
                                  project.extra.get("min_reader_version", 1)),
        "building": {**project.building_extra, "next_id": project.next_id,
                     "levels": levels, "walls": walls, "openings": openings, "slabs": slabs,
                     "room_names": room_names, "site": site},
    }


def from_dict(data) -> Project:
    if not isinstance(data, dict) or data.get("file_type") != FILE_TYPE:
        raise ProjectFileError("This is not a Maurer project. Choose a .maurer file.")
    try:
        if int(data["min_reader_version"]) > SCHEMA_VERSION:
            raise NewerFileError("This project needs a newer Maurer. Update Maurer and try again.")
        while int(data["schema_version"]) in _MIGRATIONS:
            data = _MIGRATIONS[int(data["schema_version"])](data)
        building = data["building"]
        levels = {}
        for item in building["levels"]:
            level = Level(int(item["id"]), str(item["name"]), _number(item["elevation"]),
                          _unknown(item, _LEVEL))
            _new_id(level.id, levels)
            levels[level.id] = level
        if not levels:
            raise ValueError("no levels")
        walls = {}
        for item in building["walls"]:
            start, end = (tuple(_number(v) for v in item[key]) for key in ("start", "end"))
            wall = Wall(int(item["id"]), int(item["level_id"]), start, end,
                        _number(item["thickness"]), _number(item["height"]), _unknown(item, _WALL))
            if (len(start) != 2 or len(end) != 2 or start == end or wall.level_id not in levels
                    or wall.thickness <= 0 or wall.height <= 0):
                raise ValueError("impossible wall")
            _new_id(wall.id, levels, walls)
            walls[wall.id] = wall
        openings = {}
        for item in building["openings"]:
            opening = Opening(int(item["id"]), int(item["wall_id"]), str(item["kind"]),
                              *(_number(item[k]) for k in ("offset", "width", "height", "sill")),
                              _unknown(item, _OPENING))
            others = [o for o in openings.values() if o.wall_id == opening.wall_id]
            if opening_rules.problem(walls[opening.wall_id], opening, others):
                raise ValueError("impossible opening")
            _new_id(opening.id, levels, walls, openings)
            openings[opening.id] = opening
        slabs = {}
        for item in building["slabs"]:
            # 0.3 may edit a version 4 file without slabs, and adds its own kind.
            if isinstance(item, dict) and "outline" not in item:
                item = _outlined(item)
            outline = tuple(tuple(_number(v) for v in point) for point in item["outline"])
            slab = Slab(int(item["id"]), int(item["level_id"]), outline,
                        _number(item["thickness"]), _unknown(item, _SLAB))
            if (any(len(point) != 2 for point in outline) or slab.level_id not in levels
                    or not slab_rules.possible(slab)):
                raise ValueError("impossible slab")
            _new_id(slab.id, levels, walls, openings, slabs)
            slabs[slab.id] = slab
        room_names = {}
        for item in building["room_names"]:
            at = tuple(_number(v) for v in item["at"])
            tag = RoomName(int(item["id"]), int(item["level_id"]), at, str(item["name"]),
                           _unknown(item, _ROOM_NAME))
            if len(at) != 2 or not tag.name.strip():
                raise ValueError("impossible room name")
            _new_id(tag.id, levels, walls, openings, slabs, room_names)
            if tag.level_id in levels:  # 0.4 deletes a level without knowing about its names
                room_names[tag.id] = tag
        site = None
        if building["site"] is not None:
            item = building["site"]
            site = Site(*(_number(item[name]) for name in site_rules.LIMITS),
                        _unknown(item, _SITE))
            if not site_rules.possible(site):
                raise ValueError("impossible location")
        ids = (*levels, *walls, *openings, *slabs, *room_names)
        next_id = max([int(building["next_id"]), *(i + 1 for i in ids)])
        extra = _unknown(data, _ROOT)
        if int(data["schema_version"]) > SCHEMA_VERSION:
            extra["schema_version"] = int(data["schema_version"])
            extra["min_reader_version"] = int(data["min_reader_version"])
        return Project(levels, walls, next_id, extra, _unknown(building, _BUILDING), openings, slabs,
                       room_names, site)
    except (KeyError, TypeError, ValueError, OverflowError) as error:
        raise ProjectFileError(
            "This project file is damaged. Try the .bak file next to it.") from error


def _mark_of(data: bytes) -> str:
    """Tells one content of a file from another."""
    return hashlib.sha256(data).hexdigest()


def mark(path) -> str | None:
    """The mark of what the file holds now; None when there is no file.

    Raises OSError when there is one that cannot be read.
    """
    try:
        return _mark_of(Path(path).read_bytes())
    except FileNotFoundError:
        return None


def load_marked(path) -> tuple[Project, str]:
    """The project and the mark of exactly the content it was read from."""
    try:
        content = Path(path).read_bytes()
        data = json.loads(content.decode("utf-8"))
    except OSError as error:
        raise ProjectFileError("The file could not be read. Check that it still exists.") from error
    except (ValueError, RecursionError) as error:
        raise ProjectFileError(
            "This project file is damaged. Try the .bak file next to it.") from error
    return from_dict(data), _mark_of(content)


def load(path) -> Project:
    return load_marked(path)[0]


def _schema_of(data: bytes) -> int | None:
    try:
        return int(json.loads(data.decode("utf-8"))["schema_version"])
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None


def _temporary(path: Path) -> Path:
    """A name of its own for each save, so two windows never share a half-written file."""
    # Not built from the project name, which may already be as long as the system allows.
    return path.with_name(f".maurer-{uuid.uuid4().hex}.tmp")


def _create(path: Path, data: bytes, mode: int | None) -> None:
    """Write a new file. With a mode, it is never more open than that, not even briefly."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    handle = os.open(path, flags, 0o666 if mode is None else 0o600)
    with os.fdopen(handle, "wb") as file:
        file.write(data)
    if mode is not None:
        os.chmod(path, mode)


def publish(data: bytes, target: Path, mode: int | None = None) -> None:
    """The target changes only once the new content is complete."""
    partial = _temporary(target)
    try:
        _create(partial, data, mode)
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def _replace_keeping_backups(path: Path, data: bytes) -> None:
    # Read once: what is checked is exactly what gets backed up, whoever else is saving.
    previous = path.read_bytes()
    mode = path.stat().st_mode & 0o777
    old = _schema_of(previous)
    if old is not None and old < SCHEMA_VERSION:
        # Kept for good the first time an older format is written over.
        keep = path.with_name(f"{path.name}.v{old}.bak")
        if not keep.exists():
            publish(previous, keep, mode)
    backup = path.with_name(path.name + ".bak")
    older = backup.read_bytes() if backup.exists() else None
    publish(previous, backup, mode)
    try:
        publish(data, path, mode)
    except OSError:
        # Nothing was saved, so the last good backup goes back.
        if older is None:
            backup.unlink()
        else:
            publish(older, backup, mode)
        raise


def save(project: Project, path) -> str:
    """Keep the previous file as .bak, then replace it in one step. Returns the new mark."""
    path = Path(path)
    data = json.dumps(to_dict(project), indent=2).encode("utf-8")
    try:
        if path.exists():
            _replace_keeping_backups(path, data)
        else:
            publish(data, path, None)
    except OSError as error:
        raise ProjectFileError(
            "The project could not be saved. Try another folder with Save as.") from error
    return _mark_of(data)
