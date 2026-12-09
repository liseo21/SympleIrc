"""Answering your last private message from anywhere (release 3.31).

  /answer             says who your last private message was from, and where
  /answer thank you   sends "thank you" to them privately, on their server,
                      while you stay where you are

Control+Shift+F9 puts /answer in the typing box: type your words and Enter."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame


def latest(frame: MainFrame) -> tuple[ServerConnection, str] | None:
    """The server and nickname of the newest private message, on any server."""
    found = [(conn.last_private, conn) for conn in frame.connections if conn.last_private]
    if not found:
        return None
    (_, nick), conn = max(found, key=lambda item: item[0][0])
    return conn, nick


def command(frame: MainFrame, argument: str) -> None:
    """/answer [words]."""
    say = frame.review.speak_now
    found = latest(frame)
    if found is None:
        say("No one has sent you a private message since the program started.")
        return
    conn, nick = found
    text = argument.strip()
    if not text:
        say(f"Your last private message was from {nick}, on {conn.name}. /answer and words sends to them.")
        return
    if not conn.connected:
        say(f"Not connected to {conn.name} right now, so it was not sent.")
        return
    if not conn.send_chat(nick, text):
        return
    conn.show_own(f"You to {nick}: {text}", nick, f"{conn.nick}: {text}")
    if frame.servers.active is not conn or (conn.channel or "").lower() != nick.lower():
        say(f"Sent to {nick}.")
