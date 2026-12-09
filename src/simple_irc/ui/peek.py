"""Hearing another channel without going there (release 3.32).

  /peek #python      says the last 3 messages in #python, on the server you are
                     on, while you stay where you are
  /peek python 5     the last 5 (at most 10); the # can be left out
  /peek bob          the last messages in your conversation with bob

Only messages from people count, not joins and leaves. They are remembered
from when the program started. Control+Shift+F12 puts /peek in the typing box."""

from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

KEPT = 10
SAID = 3
USAGE = (
    "Usage: /peek and a channel or nickname, then how many if not 3, such as /peek #python or /peek bob 5."
)


class Peek:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.recent: dict[tuple[str, str], deque[str]] = {}

    def record(self, source: ServerConnection | None, place: str | None, text: str) -> None:
        """A message from someone, shown just now."""
        if source is None or not place:
            return
        key = (source.profile.id, irc_lower(place))
        kept = self.recent.get(key)
        if kept is None:
            kept = self.recent[key] = deque(maxlen=KEPT)
        kept.append(text)

    def command(self, argument: str) -> None:
        """/peek place [count]."""
        frame = self.frame
        say = frame.review.speak_now
        words = argument.split()
        if not words or len(words) > 2 or (len(words) == 2 and not words[1].isdigit()):
            say(USAGE)
            return
        count = min(KEPT, max(1, int(words[1]))) if len(words) == 2 else SAID
        conn = frame.servers.active
        if conn is None:
            say("No server is set up. Press Control+comma to add one.")
            return
        name = words[0]
        place = conn.find_place(name)
        if place is None and name[:1] not in ("#", "&"):
            place = conn.find_place("#" + name)
        if place is None:
            say(f"You are not in {name} on {conn.name}.")
            return
        kept = list(self.recent.get((conn.profile.id, irc_lower(place)), ()))[-count:]
        if not kept:
            say(f"Nothing has been said in {place} since the program started.")
            return
        say(f"Last {len(kept)} in {place}: " + ". ".join(kept))
