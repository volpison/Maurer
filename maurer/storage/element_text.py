# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""One wall, door, window or slab as text, written as it is in a .maurer file."""

import json
import math

from maurer.core import openings, slabs, walls
from maurer.core.model import Project
from maurer.storage import project_file

_KINDS = ("walls", "openings", "slabs")
_NUMBERS = {"walls": ("thickness", "height"), "openings": ("offset", "width", "height", "sill"),
            "slabs": ("thickness",)}
_POINTS = {"walls": ("start", "end"), "openings": (), "slabs": ()}
_LINK = {"walls": "level_id", "openings": "wall_id", "slabs": "level_id"}
_FAR = 1e6  # metres; far beyond any building, and safe for the geometry
_DEEPEST = 32  # lists and objects inside one another; far below what saving can manage
_TOO_DEEP = "A value is nested too deeply: remove some of its brackets."


class TextError(Exception):
    """A message meant for the user: why the text cannot be applied."""


def _kind_of(project: Project, element_id: int) -> str:
    return next(name for name in _KINDS if element_id in getattr(project, name))


def _entry(data: dict, kind: str, element_id: int) -> dict:
    return next(item for item in data["building"][kind] if item["id"] == element_id)


def text(project: Project, element_id: int) -> str:
    kind = _kind_of(project, element_id)
    item = _entry(project_file.to_dict(project), kind, element_id)
    first = ("id", _LINK[kind])
    ordered = {key: item[key] for key in first} | {
        key: value for key, value in item.items() if key not in first}
    # A point or an outline reads best on one line.
    lines = [f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in ordered.items()]
    return "{\n" + ",\n".join(lines) + "\n}"


def _no_repeats(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise TextError(f'"{key}" appears twice. Keep one of them.')
        found[key] = value
    return found


def _too_deep(value) -> bool:
    level = [value]
    for _ in range(_DEEPEST + 1):
        level = [inner for found in level if isinstance(found, (dict, list))
                 for inner in (found.values() if isinstance(found, dict) else found)]
    return bool(level)


def _parsed(written: str) -> dict:
    try:
        item = json.loads(written, object_pairs_hook=_no_repeats)
        json.dumps(item, allow_nan=False)  # it has to fit in a project file
    except json.JSONDecodeError as error:
        raise TextError(f"Line {error.lineno}, column {error.colno}: this is not valid JSON. "
                        "Check the commas, quotes and brackets.") from error
    except RecursionError as error:
        raise TextError(_TOO_DEEP) from error
    except ValueError as error:
        raise TextError("A value is too large or not a number.") from error
    if not isinstance(item, dict):
        raise TextError("Keep the braces { } around the whole element.")
    if _too_deep(item):
        raise TextError(_TOO_DEEP)
    return item


def _number(value, name: str, kept=()) -> float:
    """kept are values the element already has, which the size limit leaves alone."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TextError(f'"{name}" must be a number, without quotes.')
    try:
        number = float(value)
    except OverflowError:
        number = math.inf
    if not math.isfinite(number) or (abs(number) > _FAR and number not in kept):
        raise TextError(f'"{name}" is too large.')
    return number


def _point(value, name: str, kept=()) -> tuple:
    """kept are points the element already has; each coordinate is compared on its own axis."""
    if not isinstance(value, list) or len(value) != 2:
        raise TextError(f'"{name}" must be two numbers in brackets, like [1.5, 2.0].')
    return tuple(_number(v, name, tuple(point[axis] for point in kept))
                 for axis, v in enumerate(value))


def _check(project: Project, kind: str, element_id: int, item: dict) -> None:
    """Raise TextError with the reason when the item cannot take the element's place."""
    needed = ["id", _LINK[kind], *_POINTS[kind], *_NUMBERS[kind]]
    needed += {"walls": [], "openings": ["kind"], "slabs": ["outline"]}[kind]
    missing = [name for name in needed if name not in item]
    if missing:
        raise TextError(f'"{missing[0]}" is missing. Check the spelling of the names.')
    if type(item["id"]) is not int or item["id"] != element_id:
        raise TextError(f'The "id" cannot be changed. It is {element_id}.')
    link = item[_LINK[kind]]
    others = project.walls if kind == "openings" else project.levels
    if type(link) is not int or link not in others:
        raise TextError(f'There is no {"wall" if kind == "openings" else "level"} with the '
                        f'"id" in "{_LINK[kind]}".')
    # What the file already holds was accepted on opening, so only changes are limited.
    old = getattr(project, kind)[element_id]
    numbers = {name: _number(item[name], name, (getattr(old, name),)) for name in _NUMBERS[kind]}
    points = {name: _point(item[name], name, (getattr(old, name),)) for name in _POINTS[kind]}
    if kind == "openings":
        if not isinstance(item["kind"], str) or item["kind"] not in openings.DEFAULTS:
            raise TextError('"kind" must be "door" or "window".')
    elif kind == "slabs":
        if not isinstance(item["outline"], list):
            raise TextError('"outline" must be a list of corners, like [[0, 0], [4, 0], [4, 3]].')
        corners = [_point(corner, "outline", old.outline) for corner in item["outline"]]
        reason = slabs.problem(corners)
        if reason:
            raise TextError(reason)
        if numbers["thickness"] <= 0:
            raise TextError('"thickness" must be more than zero.')
    else:
        moved = (points["start"], points["end"]) != (old.start, old.end)
        if points["start"] == points["end"] or (
                moved and math.dist(points["start"], points["end"]) < walls.MIN_LENGTH):
            raise TextError('The wall is too short: move "start" and "end" apart.')
        if min(numbers.values()) <= 0:
            raise TextError('"thickness" and "height" must be more than zero.')


def apply(project: Project, element_id: int, written: str) -> Project:
    """A copy of the project with the element as written; TextError when it cannot be.

    The result is checked as a file being opened is, and names that Maurer does not know
    are kept.
    """
    kind = _kind_of(project, element_id)
    item = _parsed(written)
    _check(project, kind, element_id, item)
    data = project_file.to_dict(project)
    entry = _entry(data, kind, element_id)
    entry.clear()
    entry.update(item)
    changed = project.copy()
    try:
        element = getattr(project_file.from_dict(data), kind)[element_id]
    except project_file.ProjectFileError as error:
        reason = _fit_problem(project, kind, element_id, item)
        raise TextError(reason or "Maurer cannot use these values.") from error
    getattr(changed, kind)[element_id] = element
    return changed


def _fit_problem(project: Project, kind: str, element_id: int, item: dict) -> str | None:
    """Why doors and windows would no longer fit, in words for the user."""
    if kind == "openings":
        draft = openings.draft(project, item["wall_id"], item["kind"], item["offset"],
                               width=item["width"], height=item["height"], sill=item["sill"])
        others = [o for o in openings.in_wall(project, item["wall_id"]) if o.id != element_id]
        return openings.problem(project.walls[item["wall_id"]], draft, others)
    if kind == "walls":
        return openings.wall_change_problem(
            project, element_id, start=tuple(item["start"]), end=tuple(item["end"]),
            thickness=item["thickness"], height=item["height"])
    return None
