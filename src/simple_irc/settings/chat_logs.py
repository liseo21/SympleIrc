"""Chat logs, if you switch them on in settings: one text file for each channel
or private conversation each day, in the logs folder inside the SimpleIRC folder:
    logs\\Libera\\#python 2026-12-05.txt
Each line starts with the time it arrived. Off unless you choose it."""

import re
import threading
from datetime import datetime
from pathlib import Path

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.paths import data_folder

LOGS = "logs"
MAX_NAME = 80  # a server or place name is cut to this many characters in a file name

# Characters Windows does not allow in file names, and control characters.
NOT_ALLOWED = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
# Names Windows keeps for devices, even with an ending: CON.txt is still CON.
RESERVED = {"con", "prn", "aux", "nul", *(f"com{n}" for n in range(10)), *(f"lpt{n}" for n in range(10))}

_lock = threading.Lock()  # messages arrive on each server's thread, and yours on the window's


def logs_folder() -> Path:
    return data_folder() / LOGS


def safe_name(name: str) -> str:
    """name, made safe to use in a file name: characters Windows refuses become _,
    and a device name such as CON gets _ in front, so the file can always be made."""
    name = NOT_ALLOWED.sub("_", name).strip().rstrip(". ")[:MAX_NAME].rstrip(". ")
    if not name:
        return "_"
    if name.split(".")[0].lower() in RESERVED:
        return "_" + name
    return name


def log_path(server: str, place: str, when: datetime) -> Path:
    """The file for one place on one day. Capitals in the place do not matter, as in IRC."""
    return logs_folder() / safe_name(server) / f"{safe_name(irc_lower(place))} {when:%Y-%m-%d}.txt"


def write(server: str, place: str, text: str, when: datetime | None = None) -> str | None:
    """Add a line to a place's log. Returns None if it worked, or what went wrong."""
    when = when or datetime.now()
    path = log_path(server, place, when)
    line = f"{when:%H:%M:%S} {text}".replace("\r", " ").replace("\n", " ") + "\n"
    try:
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", errors="replace") as file:
                file.write(line)
    except OSError as error:
        return error.strerror or str(error)
    return None
