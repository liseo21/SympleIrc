"""Snoozing a channel (release 3.48).

  /snooze 30m     the channel or conversation you are in speaks only mentions
                  for 30 minutes (at most a day), then speaks again by itself
  /snooze         says whether it is snoozed, and until when
  /snooze off     wakes it now

Kept only while the program runs. /speak, which stays, is for longer."""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame, argument: str) -> None:
    """/snooze."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    place = conn.channel
    word = argument.strip().lower()
    until = conn.snoozed_until(place)
    if not word:
        if until:
            at = datetime.fromtimestamp(until).strftime("%H:%M")
            say(
                f"{place} is snoozed until {at}, {how_long(until - time.time())} from now. "
                "/snooze off wakes it."
            )
        else:
            say(f"{place} is not snoozed. /snooze and a time, such as /snooze 30m, snoozes it.")
        return
    if word == "off":
        if not until:
            say(f"{place} is not snoozed.")
            return
        conn.snooze(place, 0)
        if conn.snoozed_until(place):
            say(f"{place} is still snoozed, with every channel. /snoozeall off wakes them all.")
            return
        say(f"{place} is awake: it speaks as before.")
        return
    seconds = parse_time(word)
    if seconds is None:
        say(TIME_HELP)
        return
    conn.snooze(place, seconds)
    at = datetime.fromtimestamp(time.time() + seconds).strftime("%H:%M")
    say(f"{place} is snoozed for {how_long(seconds)}, until {at}: only mentions are spoken.")
