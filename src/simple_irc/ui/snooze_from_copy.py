"""Snoozing every channel (/snoozeall, release 3.63), what one person said
(/from, release 3.64), and copying the latest messages (/copylast, release 3.65).

  /snoozeall 30m   every channel, on every server, speaks only mentions for 30
                   minutes; private messages are spoken as before.
                   /snoozeall says until when, /snoozeall off wakes them all
  /from bob        bob's last 5 messages in the channel or conversation you are
                   in, oldest first; /from bob 10 for more (at most 20)
  /copylast        Alt+Shift+C: copies the newest message where you are;
                   /copylast 3 copies the last three, one to a line"""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui import links_support
from simple_irc.ui.peek import KEPT
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

FROM_SAID = 5
FROM_MOST = 20


def snooze_all(frame: MainFrame, argument: str) -> None:
    """/snoozeall."""
    say = frame.review.speak_now
    if not frame.connections:
        say("No server is set up. Press Control+comma to add one.")
        return
    word = argument.strip().lower()
    until = max(conn.all_snoozed_until() for conn in frame.connections)
    if not word:
        if until:
            at = datetime.fromtimestamp(until).strftime("%H:%M")
            say(f"Every channel is snoozed until {at}, {how_long(until - time.time())} from now.")
        else:
            say(
                "Every channel speaks as you chose. "
                "/snoozeall and a time, such as /snoozeall 30m, snoozes them."
            )
        return
    if word == "off":
        if not until:
            say("No channels are snoozed all together.")
            return
        for conn in frame.connections:
            conn.all_snoozed = 0.0
        say("Every channel is awake: they speak as before.")
        return
    seconds = parse_time(word)
    if seconds is None:
        say(TIME_HELP)
        return
    for conn in frame.connections:
        conn.all_snoozed = time.time() + seconds
    at = datetime.fromtimestamp(time.time() + seconds).strftime("%H:%M")
    say(
        f"Every channel is snoozed for {how_long(seconds)}, until {at}: "
        "only mentions and private messages are spoken."
    )


def from_person(frame: MainFrame, argument: str) -> None:
    """/from nick [count]."""
    say = frame.review.speak_now
    words = argument.split()
    if not words or len(words) > 2 or (len(words) == 2 and not words[1].isdigit()):
        say("Usage: /from and a nickname, then how many if not 5, such as /from bob or /from bob 10.")
        return
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    nick = words[0].lstrip("@+%&~")
    count = min(FROM_MOST, max(1, int(words[1]))) if len(words) == 2 else FROM_SAID
    key = irc_lower(nick)
    found = [
        (who, text)
        for who, text, _ in conn.said_lines.get(irc_lower(conn.channel), ())
        if irc_lower(who) == key
    ]
    if not found:
        say(f"{nick} has not said anything in {conn.channel} since the program started.")
        return
    found = found[-count:]
    who = found[-1][0]
    many = "message" if len(found) == 1 else f"{len(found)} messages"
    last = "Last" if len(found) > 1 else "The last"
    say(f"{last} {many} from {who} in {conn.channel}: " + ". ".join(text for _, text in found))


def copy_last(frame: MainFrame, argument: str) -> None:
    """/copylast [count]."""
    say = frame.review.speak_now
    word = argument.strip()
    if word and not word.isdigit():
        say(f"Usage: /copylast, or /copylast and how many, up to {KEPT}.")
        return
    count = min(KEPT, max(1, int(word))) if word else 1
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    kept = list(frame.peek.recent.get((conn.profile.id, irc_lower(conn.channel)), ()))[-count:]
    if not kept:
        say(f"Nothing has been said in {conn.channel} since the program started.")
        return
    if not links_support.copy_to_clipboard("\n".join(kept)):
        say("The clipboard could not be used. Try again.")
        return
    say(f"Copied: {kept[0]}" if len(kept) == 1 else f"Copied the last {len(kept)} messages.")
