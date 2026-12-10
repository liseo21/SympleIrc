"""Who set the topic (/topicwho, release 3.81), how often a word came up
(/count, release 3.82), and a stopwatch (/stopwatch, release 3.83).

  /topicwho          who set this channel's topic, and how long ago
  /count apple       how many of the latest messages here had "apple", and
                     who said it most
  /stopwatch         starts timing; again, says how long it has been
  /stopwatch stop    says how long, and stops"""

from __future__ import annotations

import re
import time
from collections import Counter
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def topic_who(frame: MainFrame) -> None:
    """/topicwho."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    channel = conn.channel
    known = conn.topic_set.get(irc_lower(channel))
    if known is None:
        say(f"The server has not said who set the topic of {channel}.")
        return
    nick, when = known
    ago = f", {how_long(time.time() - when)} ago" if when else ""
    say(f"The topic of {channel} was set by {nick}{ago}.")


def count(frame: MainFrame, argument: str) -> None:
    """/count word."""
    say = frame.review.speak_now
    word = argument.strip()
    if not word:
        say("Usage: /count and a word, such as /count apple.")
        return
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    pattern = re.compile(r"(?<!\w)" + re.escape(word) + r"(?!\w)", re.IGNORECASE)
    lines = conn.said_lines.get(irc_lower(conn.channel), ())
    people: Counter[str] = Counter()
    names: dict[str, str] = {}
    times = 0
    for who, text, _ in lines:
        found = len(pattern.findall(text))
        if found:
            times += found
            people[irc_lower(who)] += found
            names[irc_lower(who)] = who
    span = f"the latest {len(lines)} messages in {conn.channel}"
    if not times:
        say(f"{word} is not in {span}.")
        return
    top, most = people.most_common(1)[0]
    if len(people) == 1:
        by = f", all from {names[top]}"
    else:
        by = f", most from {names[top]}, {most} time{'' if most == 1 else 's'}"
    say(f"{word} came up {times} time{'' if times == 1 else 's'} in {span}{by}.")


class Stopwatch:
    """/stopwatch, kept while the program runs."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.started: float | None = None

    def command(self, argument: str) -> None:
        say = self.frame.review.speak_now
        word = argument.strip().lower()
        if word not in ("", "stop"):
            say("Usage: /stopwatch to start or hear it, /stopwatch stop to stop it.")
            return
        if self.started is None:
            if word == "stop":
                say("The stopwatch is not running.")
                return
            self.started = time.monotonic()
            say("Stopwatch started.")
            return
        span = how_long(time.monotonic() - self.started)
        if word == "stop":
            self.started = None
            say(f"Stopwatch stopped at {span}.")
        else:
            say(f"Stopwatch: {span}.")
