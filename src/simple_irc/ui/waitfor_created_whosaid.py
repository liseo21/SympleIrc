"""Waiting for someone to speak (/waitfor, release 3.92), when a channel was
made (/created, release 3.93), and who last said a word (/whosaid, release
3.94).

  /waitfor bob     tells you, with the friends sound, the next time bob says
                   anything on this server, in a channel or privately; once
  /waitfor         who you are waiting for
  /waitfor stop    stop waiting for anyone
  /created         when the channel you are in was made
  /whosaid apple   the latest message here with "apple" in it: who, how long
                   ago, and what they said"""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

from simple_irc.network.irc_events import created_text
from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def wait_for(frame: MainFrame, argument: str) -> None:
    """/waitfor [nick | stop]."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None:
        say("No server is set up. Press Control+comma to add one.")
        return
    words = argument.split()
    if not words:
        if not conn.waiting_for:
            say("You are not waiting for anyone. /waitfor and a nickname tells you when they next speak.")
        else:
            say("Waiting for " + ", ".join(sorted(conn.waiting_for)) + ".")
        return
    if len(words) > 1:
        say("Usage: /waitfor and a nickname, such as /waitfor bob, or /waitfor stop.")
        return
    if words[0].lower() == "stop":
        conn.waiting_for.clear()
        say("You are no longer waiting for anyone.")
        return
    nick = words[0].lstrip("@+%&~")
    if irc_lower(nick) == irc_lower(conn.nick):
        say("That is you.")
        return
    conn.waiting_for.add(irc_lower(nick))
    say(f"Waiting for {nick}. You will hear when they next say something on {conn.name}.")


def created(frame: MainFrame) -> None:
    """/created."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    channel = conn.channel
    known = conn.channel_created.get(irc_lower(channel))
    if known is not None:
        say(created_text(channel, known))
        return
    if not conn.connected:
        say(f"You are not connected to {conn.name}.")
        return
    conn.created_wanted.add(irc_lower(channel))
    conn.send_raw(f"MODE {channel}")
    say(f"Asking the server when {channel} was made.")


def who_said(frame: MainFrame, argument: str) -> None:
    """/whosaid word."""
    say = frame.review.speak_now
    word = argument.strip()
    if not word:
        say("Usage: /whosaid and a word, such as /whosaid apple.")
        return
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    pattern = re.compile(r"(?<!\w)" + re.escape(word) + r"(?!\w)", re.IGNORECASE)
    for who, text, when in reversed(conn.said_lines.get(irc_lower(conn.channel), ())):
        if pattern.search(text):
            ago = how_long(max(1, time.time() - when))
            shown = text[len("\x01ACTION ") :].rstrip("\x01") if text.startswith("\x01ACTION ") else text
            say(f"{who}, {ago} ago: {shown}")
            return
    say(f"No one has said {word} in {conn.channel} since the program started.")
