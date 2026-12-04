"""Where the program keeps your files: the SimpleIRC folder inside AppData.

Your settings, sounds, scripts and the connection log all live there, not in
the program's own folder, so a new version keeps them."""

import os
from pathlib import Path


def data_folder() -> Path:
    """The SimpleIRC folder. Worked out each time, so tests can point APPDATA elsewhere."""
    base = os.environ.get("APPDATA")
    return (Path(base) if base else Path.home()) / "SimpleIRC"


def write_safely(path: Path, text: str) -> None:
    """Write a whole file so that it is either all old or all new: the text goes
    to a temporary file first, which then takes the old file's place. If the
    program or computer stops halfway, the old file is still there, whole.
    Raises OSError if it could not be written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".saving")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
