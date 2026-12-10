"""Hearing the last thing said again (/sayagain, Alt+Shift+A, release 3.95),
away for a while (/awayfor, release 3.96), and the last private message
(/lastprivate, release 3.97).

  /sayagain            the last thing the program said, again
  /awayfor 30m lunch   marked away with that reason, and back by yourself
                       after 30 minutes; /away on its own comes back sooner
  /lastprivate         the last private message you got: who, how long ago,
                       and what it said"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import wx

from simple_irc.ui import speech
from simple_irc.ui.answer import latest
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

AWAY_WORD = "Away"


def say_again(frame: MainFrame) -> None:
    """/sayagain."""
    if not speech.LAST_SAID:
        frame.review.speak_now("Nothing has been said yet.")
        return
    frame.review.speak_now(speech.LAST_SAID, as_written=True)


def away_for(frame: MainFrame, argument: str) -> None:
    """/awayfor how long [reason]."""
    say = frame.review.speak_now
    first, _, reason = argument.strip().partition(" ")
    seconds = parse_time(first) if first else None
    if seconds is None:
        say(
            "Usage: /awayfor and how long, then a reason if you like, such as /awayfor 30m lunch. "
            + TIME_HELP
        )
        return
    conn = frame.servers.active
    if conn is None or not conn.connected:
        say("You are not connected to a server.")
        return
    reason = reason.strip() or AWAY_WORD
    conn.handle_command("away", reason)
    conn.away_until = time.time() + seconds
    wx.CallLater(int(seconds * 1000), come_back, conn, conn.away_until)
    say(f"Away for {how_long(seconds)}: {reason}. You will be marked back by yourself.")


def come_back(conn: ServerConnection, until: float) -> None:
    """The time /awayfor gave is up: back, unless you came back or went away again since."""
    if conn.away_until != until:
        return
    conn.away_until = 0.0
    if conn.connected and conn.away_by_hand:
        conn.handle_command("away", "")
        conn.add_message("Your time away is up, so you are marked back.", speak=True)


def last_private(frame: MainFrame) -> None:
    """/lastprivate."""
    say = frame.review.speak_now
    found = latest(frame)
    if found is None:
        say("No one has sent you a private message since the program started.")
        return
    conn, nick = found
    when, _ = conn.last_private or (time.time(), nick)
    ago = how_long(max(1, time.time() - when))
    where = f" on {conn.name}" if len(frame.connections) > 1 else ""
    say(f"From {nick}{where}, {ago} ago: {conn.last_private_text}")
