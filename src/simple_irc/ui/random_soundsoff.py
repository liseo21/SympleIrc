"""Someone picked by chance (/random, release 3.87), and sounds off for a
while (/soundsoff, Alt+Shift+O, release 3.88).

  /random          one person in the channel you are in, picked by chance;
                   never you
  /soundsoff       sounds off for 30 minutes; again, and they are back now
  /soundsoff 10m   sounds off for that long; they come back by themselves"""

from __future__ import annotations

import random
import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

SOUNDS_OFF_FOR = 30 * 60


def pick(frame: MainFrame) -> None:
    """/random."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    others = [n for n in conn.members.nicks(conn.channel) if irc_lower(n) != irc_lower(conn.nick)]
    if not others:
        say(f"There is no one else in {conn.channel}.")
        return
    chosen = random.choice(others)
    say(f"Picked {chosen}, out of {len(others)}.")


def sounds_off(frame: MainFrame, argument: str) -> None:
    """/soundsoff [how long]."""
    say = frame.review.speak_now
    if not frame.settings.sounds:
        say("Sounds are already off, on the Sounds tab of settings.")
        return
    now = time.time()
    word = argument.strip()
    if not word and frame.sounds_off_until > now:
        frame.sounds_off_until = 0.0
        say("Sounds are back on.")
        return
    seconds = SOUNDS_OFF_FOR
    if word:
        given = parse_time(word)
        if given is None:
            say(TIME_HELP)
            return
        seconds = given
    frame.sounds_off_until = now + seconds
    say(f"Sounds off for {how_long(seconds)}. Alt+Shift+O, or /soundsoff, brings them back now.")
