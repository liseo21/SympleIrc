"""Closing every private conversation (/closeall, release 3.89), the words
used most in a channel (/topwords, release 3.90), and emptying the message
list (/clear, release 3.91).

  /closeall   close every private conversation, on every server; channels
              and direct chats stay open
  /topwords   the five words used most in the latest messages here, leaving
              out little words such as "the"
  /clear      empty the message list of the window you are in; chat logs
              are kept"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from simple_irc.network.server_connection import is_direct
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

TOP_WORDS = 5
WORD = re.compile(r"[^\W\d_][\w']*")
LINK = re.compile(r"\S+://\S+|www\.\S+")
# Little words that say nothing about what people are talking about.
LITTLE_TEXT = """the and for you are but not this that with have was what can all just its it's
from they them their there then than your yours our out who how why when where
will would could should has had did does doing been being get got one some any
about into over also very much more like yes yeah okay lol haha too now here
his her him she hers he's she's i'm i've i'll you're don't can't isn't it'll that's
well really think know want make made going say said see way only even still"""
LITTLE = frozenset(LITTLE_TEXT.split())


def close_all(frame: MainFrame) -> None:
    """/closeall."""
    closed = 0
    for conn in frame.connections:
        for name in [q for q in conn.queries if not is_direct(q)]:
            conn.close_query(name)
            closed += 1
    say = frame.review.speak_now
    if not closed:
        say("You have no private conversations open.")
        return
    frame.buffers.follow()
    say(f"Closed {closed} private conversation{'' if closed == 1 else 's'}.")


def top_words(frame: MainFrame) -> None:
    """/topwords."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    lines = conn.said_lines.get(irc_lower(conn.channel), ())
    people = {irc_lower(n) for n in conn.members.nicks(conn.channel)} | {irc_lower(line[0]) for line in lines}
    counted: Counter[str] = Counter()
    for _, text, _ in lines:
        for word in WORD.findall(LINK.sub(" ", text.replace("\x01ACTION ", ""))):
            low = word.lower().strip("'")
            if len(low) >= 3 and low not in LITTLE and irc_lower(low) not in people:
                counted[low] += 1
    if not counted:
        say(f"There are no words to count yet in {conn.channel}.")
        return
    top = ", ".join(f"{word} {count}" for word, count in counted.most_common(TOP_WORDS))
    say(f"Most used in the latest {len(lines)} messages in {conn.channel}: {top}.")


def clear(frame: MainFrame) -> None:
    """/clear."""
    buffers = frame.buffers
    buffer = buffers.buffer(buffers.shown)
    buffer.lines.clear()
    buffer.times.clear()
    buffer.refs.clear()
    buffers.show(buffers.shown, take_typing=False)
    frame.review.speak_now("Cleared the message list here. Your chat logs are kept.")
