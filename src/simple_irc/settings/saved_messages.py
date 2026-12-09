"""Messages you saved, kept between visits (release 3.14).

Control+F11, or /savemessage, saves a line from the message list; Shift+F11, or
/saved, lists them (saved_window.py), where each can have a note of your own
(release 3.21). They are kept in saved_messages.json in
the program's settings folder, newest last, and go into a backup with your
settings."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from simple_irc.settings.paths import data_folder, write_safely

log = logging.getLogger(__name__)

FILE_NAME = "saved_messages.json"
MAX_SAVED = 1000  # the oldest go once there are more
MAX_TEXT = 2000  # characters kept of each
MAX_NOTE = 300  # characters kept of a note


@dataclass(frozen=True)
class SavedMessage:
    text: str  # the line as it was shown
    where: str = ""  # the server and channel or conversation, if known
    saved: str = ""  # when you saved it, as 2026-12-09 14:05
    note: str = ""  # your own words about it (release 3.21)


def path() -> Path:
    return data_folder() / FILE_NAME


def load() -> list[SavedMessage]:
    """Your saved messages, oldest first. Nothing if there are none, or the file is damaged."""
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw[-MAX_SAVED:]:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not item["text"]:
            continue
        where, saved, note = item.get("where", ""), item.get("saved", ""), item.get("note", "")
        found.append(
            SavedMessage(
                item["text"][:MAX_TEXT],
                where if isinstance(where, str) else "",
                saved if isinstance(saved, str) else "",
                note[:MAX_NOTE] if isinstance(note, str) else "",
            )
        )
    return found


def store(items: list[SavedMessage]) -> bool:
    """Save the list. True if it worked."""
    try:
        write_safely(path(), json.dumps([asdict(item) for item in items[-MAX_SAVED:]], indent=1))
    except OSError:
        log.exception("Could not save the saved messages")
        return False
    return True


def as_text(items: list[SavedMessage]) -> str:
    """The messages as a text file (release 3.30): each with its note, where and when,
    and a blank line after it."""
    parts = []
    for item in items:
        lines = [item.text]
        if item.note:
            lines.append(f"Note: {item.note}")
        about = ", ".join(part for part in (item.where, f"saved {item.saved}" if item.saved else "") if part)
        if about:
            lines.append(about[:1].upper() + about[1:])
        parts.append("\n".join(lines))
    return "\n\n".join(parts) + "\n"


def export(items: list[SavedMessage], target: Path) -> None:
    """Write them to target. Raises OSError if it could not be written."""
    target.write_text(as_text(items), encoding="utf-8-sig")  # so Notepad knows it is UTF-8
