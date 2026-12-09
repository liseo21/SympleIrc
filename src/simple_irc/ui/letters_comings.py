"""Spelling a name (/letters, release 3.66), and who came and went (/joined,
release 3.68). Ignoring someone for a while (release 3.67) is in
typed_commands.py, with /ignore.

  /letters bob_99    "b, o, b, underscore, 9, 9": a nickname, or any word,
                     letter by letter, saying capitals and naming signs
  /joined            who joined, left or quit the channel you are in during
                     the last 10 minutes, oldest first; /joined 1h for an hour"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_LETTERS = 60
JOINED_FOR = 600
SIGNS = {
    "_": "underscore",
    "-": "dash",
    "|": "bar",
    "[": "open bracket",
    "]": "close bracket",
    "{": "open brace",
    "}": "close brace",
    "^": "caret",
    "`": "backtick",
    "\\": "backslash",
    ".": "dot",
    "@": "at",
    "#": "hash",
    "&": "and sign",
    "+": "plus",
    "~": "tilde",
    "%": "percent",
    "!": "exclamation mark",
    "'": "apostrophe",
    " ": "space",
}


def spelled(text: str) -> str:
    """Each character in words: "capital B, o, b, underscore"."""
    out = []
    for char in text:
        if char in SIGNS:
            out.append(SIGNS[char])
        elif char.isalpha() and char.isupper():
            out.append(f"capital {char}")
        else:
            out.append(char)
    return ", ".join(out)


def letters(frame: MainFrame, argument: str) -> None:
    """/letters text."""
    say = frame.review.speak_now
    text = argument.strip()
    if not text:
        say("Usage: /letters and a nickname or word, such as /letters bob_99.")
        return
    if len(text) > MAX_LETTERS:
        say(f"That is too long to spell: at most {MAX_LETTERS} characters.")
        return
    say(spelled(text))


def joined(frame: MainFrame, argument: str) -> None:
    """/joined [how long]."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    seconds = JOINED_FOR
    if argument.strip():
        given = parse_time(argument.strip())
        if given is None:
            say(TIME_HELP)
            return
        seconds = given
    since = time.time() - seconds
    found = [
        f"{nick} {what}"
        for when, nick, what in conn.comings.get(irc_lower(conn.channel), ())
        if when >= since
    ]
    span = how_long(seconds)
    if not found:
        say(f"No one joined or left {conn.channel} in the last {span}.")
        return
    say(f"In the last {span} in {conn.channel}: " + ", ".join(found) + ".")
