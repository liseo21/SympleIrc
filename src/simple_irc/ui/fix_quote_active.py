"""Fixing a typo in what you just sent (/fix, release 3.51), who is talking now
(/active, release 3.52), and quoting a message (/cite, release 3.53).

  /fix teh the     if your last message where you are had "teh" in it, sends
                   "*the" there, the usual way to correct a word on IRC
  /fix the         sends "*the" without checking
  /active          who has spoken in the channel you are in, in the last 10
                   minutes, busiest first; /active 1h for the last hour
  /cite            Alt+Shift+Q: the message you are on in the message list,
                   or else the newest one where you are, put in the typing box
                   in quotes, so you can answer it with its words in front"""

from __future__ import annotations

import time
from collections import Counter
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

ACTIVE_FOR = 600  # /active looks back 10 minutes unless told otherwise
MAX_QUOTE = 300


def fix(frame: MainFrame, argument: str) -> None:
    """/fix [wrong] right."""
    say = frame.review.speak_now
    words = argument.split()
    if not words or len(words) > 2:
        say("Usage: /fix and the right word, or the wrong word then the right one, such as /fix teh the.")
        return
    conn = frame.servers.active
    if conn is None or not conn.channel or not conn.connected:
        say("Go to a channel or conversation first.")
        return
    if len(words) == 2:
        last = conn.last_sent.get(irc_lower(conn.channel), "")
        if not last:
            say(f"You have not sent anything in {conn.channel} since the program started.")
            return
        if words[0].lower() not in last.lower():
            say(f'Your last message in {conn.channel} has no "{words[0]}".')
            return
    frame.commands.send_text("*" + words[-1])


def active(frame: MainFrame, argument: str) -> None:
    """/active [how long]."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    seconds = ACTIVE_FOR
    if argument.strip():
        given = parse_time(argument.strip())
        if given is None:
            say(TIME_HELP)
            return
        seconds = given
    since = time.time() - seconds
    spoke = Counter(nick for when, nick in conn.spoken.get(irc_lower(conn.channel), ()) if when >= since)
    span = how_long(seconds)
    if not spoke:
        say(f"No one has spoken in {conn.channel} in the last {span}.")
        return
    people = "1 person" if len(spoke) == 1 else f"{len(spoke)} people"
    names = ", ".join(f"{nick} {count}" for nick, count in spoke.most_common())
    say(f"{people} spoke in {conn.channel} in the last {span}: {names}.")


def quote(frame: MainFrame) -> None:
    """/cite."""
    say = frame.review.speak_now
    text = frame.saved.chosen_text() if frame.saved.on_message_list() else ""
    if not text:
        conn = frame.servers.active
        kept = (
            frame.peek.recent.get((conn.profile.id, irc_lower(conn.channel)), ())
            if conn and conn.channel
            else ()
        )
        text = kept[-1] if kept else ""
    text = " ".join(text.split())[:MAX_QUOTE]
    if not text:
        say("There is no message here to quote.")
        return
    box = frame.input_box
    box.SetValue(f'"{text}" ')
    box.SetInsertionPointEnd()
    box.SetFocus()
    say(f"Quoted in the typing box: {text}")
