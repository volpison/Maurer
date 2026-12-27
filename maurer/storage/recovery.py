# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Recovery copies of unsaved work. See docs/technical/file-format.md."""

import json
from pathlib import Path

from maurer.core.model import Project
from maurer.storage import project_file
from maurer.storage.project_file import ProjectFileError

FILE_TYPE = "maurer-recovery"
SUFFIX = ".recovery"


def write(path, project: Project, original: str | None) -> None:
    """Replace the recovery copy in one step. The user's own file is never touched."""
    data = {"file_type": FILE_TYPE, "original": original,
            "project": project_file.to_dict(project)}
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        project_file.publish(json.dumps(data).encode("utf-8"), Path(path))
    except OSError as error:
        raise ProjectFileError(
            "The recovery copy could not be written. Save your project now.") from error


def read(path) -> tuple[Project, str | None]:
    """The unsaved project and the file it came from, if it had one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data["file_type"] != FILE_TYPE:
            raise ValueError("not a recovery copy")
        original = data["original"]
        if original is not None and not isinstance(original, str):
            raise ValueError("bad original path")
        return project_file.from_dict(data["project"]), original
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        raise ProjectFileError("A recovery copy is damaged and could not be read.") from error
