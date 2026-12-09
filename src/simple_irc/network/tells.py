"""A message for someone, sent when they are next seen (release 3.28).

  /tell bob see you at 8     waits until bob is next seen on this server, then
                             sends "see you at 8" to bob privately
  /tell                      says what is waiting, numbered
  /tell cancel 2             cancels the second; /tell cancel all, all of them

Someone is seen when they join one of your channels, say something where you
can see it, or change their nickname to the one you gave. Old messages fetched
from history do not count. What is waiting is kept only for that server, and
only while the program runs, unless you chose to keep reminders when it closes
(Window tab, release 3.33): then it is kept in tells.json in the settings folder
too, and waits again when the program starts."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.paths import data_folder, write_safely

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

log = logging.getLogger(__name__)

FILE_NAME = "tells.json"
MAX_TELLS = 50
MAX_TEXT = 2000
USAGE = (
    "Usage: /tell and a nickname, then the message, such as /tell bob see you at 8. "
    "/tell on its own lists them."
)


class Tells:
    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.waiting: list[tuple[str, str]] = []  # (nickname, message), oldest first
        self.lock = threading.Lock()  # seen on the network's thread, added on the window's

    def add(self, nick: str, text: str) -> str:
        """Wait to send text to nick. What to tell you."""
        with self.lock:
            if len(self.waiting) >= MAX_TELLS:
                return f"{MAX_TELLS} are already waiting. Cancel some with /tell cancel."
            self.waiting.append((nick, text[:MAX_TEXT]))
        save_all(self.conn.frame)
        return f"When {nick} is next seen on {self.conn.name}, this is sent to them: {text}"

    def listed(self) -> str:
        with self.lock:
            waiting = list(self.waiting)
        if not waiting:
            return "No messages are waiting for anyone. /tell and a nickname, then a message, adds one."
        items = ". ".join(f"{n}, for {nick}: {text}" for n, (nick, text) in enumerate(waiting, 1))
        return f"{len(waiting)} waiting: {items}. /tell cancel and a number cancels one."

    def cancel(self, which: str) -> str:
        with self.lock:
            if which == "all":
                self.waiting.clear()
                nick = text = ""
            elif not which.isdigit() or not 1 <= int(which) <= len(self.waiting):
                return f"There is no number {which}. /tell lists them."
            else:
                nick, text = self.waiting.pop(int(which) - 1)
        save_all(self.conn.frame)
        if not nick:
            return "Cancelled them all."
        return f"Cancelled the message for {nick}: {text}"

    def seen(self, nick: str) -> None:
        """nick was just seen: send what is waiting for them."""
        if not self.waiting or not nick:
            return
        key = irc_lower(nick)
        with self.lock:
            due = [text for who, text in self.waiting if irc_lower(who) == key]
            if not due:
                return
            self.waiting = [(who, text) for who, text in self.waiting if irc_lower(who) != key]
        conn = self.conn
        save_all(conn.frame)
        for text in due:
            if not conn.send_chat(nick, text):
                continue
            conn.show_own(f"You to {nick}: {text}", nick, f"{conn.nick}: {text}")
            conn.add_message(f"{nick} was just seen, so your message was sent to them.", speak=True)


# ---- kept when the program closes, if you chose to (release 3.33) ----


def path() -> Path:
    return data_folder() / FILE_NAME


def save_all(frame: object) -> None:
    """Keep what is waiting on every server, if you chose to keep reminders;
    otherwise make sure nothing is kept."""
    settings = getattr(frame, "settings", None)
    connections = getattr(frame, "connections", [])
    try:
        if settings is not None and settings.keep_reminders:
            data = [
                {"server": conn.profile.id, "nick": nick, "text": text}
                for conn in connections
                for nick, text in list(conn.tells.waiting)
            ]
            write_safely(path(), json.dumps(data, indent=1))
        else:
            path().unlink(missing_ok=True)
    except OSError:
        log.exception("Could not keep the /tell messages")


def load_all(connections: list[ServerConnection]) -> int:
    """Put what was kept back on its servers. How many came back."""
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return 0
    if not isinstance(raw, list):
        return 0
    by_id = {conn.profile.id: conn for conn in connections}
    count = 0
    for item in raw:
        if not isinstance(item, dict):
            continue
        server, nick, text = item.get("server"), item.get("nick"), item.get("text")
        if not all(isinstance(part, str) and part.strip() for part in (server, nick, text)):
            continue
        conn = by_id.get(str(server))
        if conn is None or " " in str(nick) or len(conn.tells.waiting) >= MAX_TELLS:
            continue
        conn.tells.waiting.append((str(nick), str(text)[:MAX_TEXT]))
        count += 1
    return count
