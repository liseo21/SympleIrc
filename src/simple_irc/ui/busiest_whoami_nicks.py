"""The busiest channels (/busiest, release 3.69), who you are (/whoami,
release 3.70), and someone's other nicknames (/nicks, release 3.71).

  /busiest      which of your channels have had the most messages in the last
                10 minutes, busiest first; /busiest 1h for an hour
  /whoami       your nickname, server, whether you are marked away, and your
                channels; and your nickname on each other connected server
  /nicks bob    the nicknames bob has used since the program started, in order"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

BUSIEST_FOR = 600
BUSIEST_NAMED = 5


def busiest(frame: MainFrame, argument: str) -> None:
    """/busiest [how long]."""
    say = frame.review.speak_now
    seconds = BUSIEST_FOR
    if argument.strip():
        given = parse_time(argument.strip())
        if given is None:
            say(TIME_HELP)
            return
        seconds = given
    since = time.time() - seconds
    several = len(frame.connections) > 1
    found = []
    for conn in frame.connections:
        for name in conn.joined:
            count = sum(1 for when, _ in conn.spoken.get(irc_lower(name), ()) if when >= since)
            if count:
                found.append((count, f"{name} on {conn.name}" if several else name))
    span = how_long(seconds)
    if not found:
        say(f"No one has spoken in your channels in the last {span}.")
        return
    found.sort(key=lambda item: -item[0])
    named = ", ".join(f"{name} {count}" for count, name in found[:BUSIEST_NAMED])
    say(f"Busiest in the last {span}: {named}.")


def whoami(frame: MainFrame) -> None:
    """/whoami."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None:
        say("No server is set up. Press Control+comma to add one.")
        return
    if not conn.connected:
        say(f"You are not connected to {conn.name}. Your nickname there will be {conn.nick}.")
        return
    parts = [f"You are {conn.nick} on {conn.name}"]
    if conn.marked_away:
        parts.append(f"marked away: {conn.away_reason}" if conn.away_reason else "marked away")
    channels = list(conn.joined)
    if channels:
        parts.append(f"in {len(channels)} channel{'' if len(channels) == 1 else 's'}: {', '.join(channels)}")
    else:
        parts.append("in no channels")
    others = [f"{c.nick} on {c.name}" for c in frame.connections if c is not conn and c.connected]
    also = f" Also {', '.join(others)}." if others else ""
    say(", ".join(parts) + "." + also)


def nicks(frame: MainFrame, argument: str) -> None:
    """/nicks nick."""
    say = frame.review.speak_now
    words = argument.split()
    if len(words) != 1:
        say("Usage: /nicks and a nickname, such as /nicks bob.")
        return
    nick = words[0].lstrip("@+%&~")
    key = irc_lower(nick)
    active = frame.servers.active
    servers = [active, *(c for c in frame.connections if c is not active)] if active else frame.connections
    for conn in servers:
        trail = conn.nick_trail.get(key)
        if trail and len(trail) > 1:
            on = "" if conn is active else f" on {conn.name}"
            say(f"Nicknames{on}: " + ", then ".join(trail) + ".")
            return
    say(f"You have not seen {nick} change nickname since the program started.")
