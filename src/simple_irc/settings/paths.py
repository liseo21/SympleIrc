"""Where the program keeps your files: the SimpleIRC folder inside AppData.

Your settings, sounds, scripts and the connection log all live there, not in
the program's own folder, so a new version keeps them.

Portable mode (release 2.10): an empty file called portable.txt beside
SimpleIRC.exe keeps everything in a SimpleIRC-data folder beside it instead,
for running from a USB stick. Only the built program looks for it, and the
installer never makes one."""

import os
import subprocess
import sys
from pathlib import Path

PORTABLE_FILE = "portable.txt"
PORTABLE_FOLDER = "SimpleIRC-data"


def program_folder() -> Path | None:
    """The folder SimpleIRC.exe is in, or None when run from the source code."""
    if not getattr(sys, "frozen", False):
        return None
    executable = Path(sys.executable)
    if sys.platform == "darwin" and executable.parents[2].suffix == ".app":
        return executable.parents[3]
    return executable.parent


def portable_folder() -> Path | None:
    """The SimpleIRC-data folder beside SimpleIRC.exe, if portable.txt is there."""
    folder = program_folder()
    if folder is not None and (folder / PORTABLE_FILE).is_file():
        return folder / PORTABLE_FOLDER
    return None


def data_folder() -> Path:
    """The SimpleIRC folder. Worked out each time, so tests can point APPDATA elsewhere."""
    portable = portable_folder()
    if portable is not None:
        return portable
    base = os.environ.get("APPDATA")
    if sys.platform == "darwin" and not base:
        return Path.home() / "Library" / "Application Support" / "SimpleIRC"
    return (Path(base) if base else Path.home()) / "SimpleIRC"


def open_folder(folder: Path) -> None:
    """Open a folder in Finder or Explorer."""
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", str(folder.resolve())], check=True, timeout=5)
    else:
        os.startfile(folder)


def write_safely(path: Path, text: str) -> None:
    """Write a whole file so that it is either all old or all new: the text goes
    to a temporary file first, which then takes the old file's place. If the
    program or computer stops halfway, the old file is still there, whole.
    Raises OSError if it could not be written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".saving")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
