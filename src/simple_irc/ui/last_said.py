"""What someone last said (release 3.43).

  /last bob     says bob's latest message, where it was and how long ago:
                "bob, 5 minutes ago in #python: see you there". The server you
                are on is looked at first, then the others.

Kept from when the program started, for messages in channels and private
messages, not old ones fetched from history."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame, argument: str) -> None:
    """/last nick."""
    say = frame.review.speak_now
    words = argument.split()
    if len(words) != 1:
        say("Usage: /last and a nickname, such as /last bob.")
        return
    nick = words[0].lstrip("@+%&~")
    active = frame.servers.active
    servers = [active, *(c for c in frame.connections if c is not active)] if active else frame.connections
    key = irc_lower(nick)
    for conn in servers:
        found = conn.last_said.get(key)
        if found is None:
            continue
        when, who, place, text = found
        where = "privately" if place[:1] not in ("#", "&") else f"in {place}"
        on = "" if conn is active else f" on {conn.name}"
        say(f"{who}, {how_long(time.time() - when)} ago {where}{on}: {text}")
        return
    say(f"{nick} has not said anything you saw since the program started.")
