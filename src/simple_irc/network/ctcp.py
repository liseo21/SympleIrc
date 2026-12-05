"""Answering CTCP requests. These are how clients ask each other things, such as
which program they are using. Replies go back as notices. They are only shown
quietly in the list, and never spoken, so they do not interrupt you."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.app_info import VERSION

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CTCP_LIMIT = 3  # at most this many replies...
CTCP_WINDOW = 10  # ...in this many seconds, so nobody can use you to flood a server

ASKED_FOR = {
    "VERSION": "your client version",
    "PING": "a ping",
    "TIME": "your time",
    "CLIENTINFO": "your client details",
}


class CtcpResponder:
    """Replying to CTCP, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.reply_times: list[float] = []  # when we last answered

    def allow_reply(self) -> bool:
        now = time.time()
        self.reply_times = [t for t in self.reply_times if now - t < CTCP_WINDOW]
        if len(self.reply_times) >= CTCP_LIMIT:
            return False
        self.reply_times.append(now)
        return True

    def on_request(self, nick: str, text: str) -> None:
        body = text.strip("\x01")
        verb, _, argument = body.partition(" ")
        verb = verb.upper()
        replies = {
            "VERSION": "Simple IRC Client " + str(VERSION),
            "PING": argument[:100],
            "TIME": time.strftime("%a %b %d %H:%M:%S %Y"),
            "CLIENTINFO": "VERSION PING TIME CLIENTINFO",
        }
        if verb not in replies:
            self.conn.add_message(f"{nick} sent a request we do not answer: {verb[:20]}.")
            return
        if not self.conn.frame.settings.ctcp_replies:
            self.conn.add_message(f"{nick} asked for {ASKED_FOR[verb]}. Not answered, as set in settings.")
            return
        self.conn.add_message(f"{nick} asked for {ASKED_FOR[verb]}.")
        if self.allow_reply():
            reply = replies[verb].replace("\r", "").replace("\n", "")
            self.conn.send_raw(f"NOTICE {nick} :\x01{verb} {reply}\x01")
