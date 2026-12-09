"""When someone was last around (/seen, release 3.46), and how busy a channel has
been (/stats, release 3.47). Both from when the program started.

  /seen bob    "bob quit 20 minutes ago." or "bob spoke in #python 2 minutes
               ago, and is in #python now." The server you are on is looked
               at first, then the others.
  /stats       for the channel you are in: how many messages since the program
               started, from how many people, and who said the most."""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MOST = 3  # people named by /stats


def seen(frame: MainFrame, argument: str) -> None:
    """/seen nick."""
    say = frame.review.speak_now
    words = argument.split()
    if len(words) != 1:
        say("Usage: /seen and a nickname, such as /seen bob.")
        return
    nick = words[0].lstrip("@+%&~")
    key = irc_lower(nick)
    active = frame.servers.active
    servers = [active, *(c for c in frame.connections if c is not active)] if active else frame.connections
    for conn in servers:
        here = sorted(name for name in conn.joined if key in conn.members.channels.get(irc_lower(name), {}))
        found = conn.seen.get(key)
        on = "" if conn is active else f" on {conn.name}"
        if found is None and not here:
            continue
        now = f"is in {', '.join(here)} now" if here else ""
        if found is None:
            say(f"{nick} {now}{on}.")
            return
        when, who, what = found
        said = f"{who} {what} {how_long(time.time() - when)} ago{on}"
        say(f"{said}, and {now}." if now else f"{said}.")
        return
    say(f"You have not seen {nick} since the program started.")


def stats(frame: MainFrame, argument: str) -> None:
    """/stats, for the channel you are in."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    place = conn.channel
    counts = conn.stats.get(irc_lower(place))
    if not counts:
        say(f"No one has said anything in {place} since the program started.")
        return
    total = sum(counts.values())
    since = datetime.fromtimestamp(conn.stats_since[irc_lower(place)]).strftime("%H:%M")
    people = "1 person" if len(counts) == 1 else f"{len(counts)} people"
    messages = "1 message" if total == 1 else f"{total} messages"
    most = ", ".join(f"{nick} {count}" for nick, count in counts.most_common(MOST))
    say(f"{place}: {messages} since {since}, from {people}. Most: {most}.")
