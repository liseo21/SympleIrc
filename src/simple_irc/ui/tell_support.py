"""/tell, typed (release 3.28): a message sent to someone when they are next seen.
The waiting and sending is in network/tells.py. Control+Shift+F8 puts /tell in
the typing box."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.network.tells import USAGE

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame, argument: str) -> None:
    """/tell nick message, /tell, or /tell cancel number or all."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.connected:
        say("Connect to a server first: /tell waits for someone on the server you are on.")
        return
    words = argument.split()
    if not words:
        say(conn.tells.listed())
        return
    if words[0].lower() == "cancel" and len(words) == 2:
        say(conn.tells.cancel(words[1].lower()))
        return
    nick, _, text = argument.strip().partition(" ")
    text = text.strip()
    if not text or nick[:1] in ("#", "&", "=", "/"):
        say(USAGE)
        return
    if nick.lower() == conn.nick.lower():
        say("That is you. /remind reminds you of something.")
        return
    say(conn.tells.add(nick, text))
