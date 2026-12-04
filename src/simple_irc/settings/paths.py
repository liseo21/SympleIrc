"""Where the program keeps your files: the SimpleIRC folder inside AppData.

Your settings, sounds, scripts and the connection log all live there, not in
the program's own folder, so a new version keeps them."""

import os
from pathlib import Path


def data_folder() -> Path:
    """The SimpleIRC folder. Worked out each time, so tests can point APPDATA elsewhere."""
    base = os.environ.get("APPDATA")
    return (Path(base) if base else Path.home()) / "SimpleIRC"
