# SPDX-FileCopyrightText: 2026 Nick Volpison (aka Nelson Volpiano Neto) and contributors
# SPDX-License-Identifier: MIT
"""Recovery copies of unsaved work. See docs/technical/file-format.md."""

import json
import os
from pathlib import Path

from maurer.core.model import Project
from maurer.storage import project_file
from maurer.storage.project_file import NewerFileError, ProjectFileError

FILE_TYPE = "maurer-recovery"
SUFFIX = ".recovery"


class KeepCopyError(ProjectFileError):
    """The copy cannot be restored now, but may be later, so it must stay as it is."""


def write(path, project: Project, original: str | None, mark: str | None = None) -> None:
    """Replace the recovery copy in one step. The user's own file is never touched."""
    data = {"file_type": FILE_TYPE, "original": original, "original_mark": mark,
            "project": project_file.to_dict(project)}
    try:
        Path(path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Unsaved work is private: only its owner may read the copy.
        project_file.publish(json.dumps(data).encode("utf-8"), Path(path), 0o600)
    except OSError as error:
        raise ProjectFileError(
            "The recovery copy could not be written. Save your project now.") from error


def original_mark(path) -> str | None:
    """The mark the original file had when this work was based on it, if the copy says."""
    try:
        found = json.loads(Path(path).read_bytes().decode("utf-8"))["original_mark"]
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None  # copies from 0.4 and earlier do not say
    return found if isinstance(found, str) else None


def read(path) -> tuple[Project, str | None]:
    """The unsaved project and the file it came from, if it had one."""
    try:
        content = Path(path).read_bytes()
    except OSError as error:
        raise KeepCopyError(
            "A recovery copy could not be read. Maurer will try again next time.") from error
    try:
        data = json.loads(content.decode("utf-8"))
        if data["file_type"] != FILE_TYPE:
            raise ValueError("not a recovery copy")
        original = data["original"]
        if original is not None and (not isinstance(original, str) or "\0" in original):
            raise ValueError("bad original path")
        if original is not None:
            os.fsencode(original)  # raises for text that cannot be a file name here
        return project_file.from_dict(data["project"]), original
    except NewerFileError as error:
        raise KeepCopyError(
            "Unsaved work was made with a newer Maurer. Update Maurer to restore it.") from error
    except (ProjectFileError, ValueError, KeyError, TypeError, RecursionError) as error:
        raise ProjectFileError("A recovery copy is damaged and could not be read.") from error
