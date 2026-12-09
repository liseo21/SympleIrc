"""How long is the message you are typing (release 3.50).

Alt+Shift+L, or /length, says how many characters are in the typing box, and
how many more fit before the server needs it sent in two parts:
"42 characters. 380 more fit in one message." A longer one says how many
parts it will be sent in. A command other than /me is counted as it is."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import split_text

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame) -> None:
    """/length."""
    say = frame.review.speak_now
    text = frame.input_box.GetValue()
    if not text:
        say("The typing box is empty.")
        return
    action = text.lower().startswith("/me ")
    body = text[4:] if action else text
    count = len(text)
    characters = "1 character" if count == 1 else f"{count} characters"
    conn = frame.servers.active
    if conn is None or not conn.channel or (text.startswith("/") and not action):
        say(f"{characters}.")
        return
    room = conn.room_for(conn.channel, action)
    used = len(body.encode("utf-8"))
    if used <= room:
        left = room - used
        say(f"{characters}. {left} more fit in one message.")
        return
    parts = len(split_text(body, room))
    say(f"{characters}. It will be sent in {parts} parts.")
