"""CTCP: how clients ask each other things, such as which program they use.

Answering: requests from other people are answered with a notice. They are only
shown quietly in the list, and never spoken, so they do not interrupt you.

Asking (release 1.1): /ctcp name request, or /version, /ping and /time with a
name, ask someone. Their answer is spoken, in plain words, such as "bob uses
mIRC 7" or "bob answered your ping in 0.42 seconds". Answers you did not ask
for stay quiet in the list, as before. Without a name, they ask the person in
the private conversation you are in."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.app_info import VERSION
from simple_irc.protocol.irc_protocol import irc_lower, remember

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CTCP_LIMIT = 3  # at most this many replies...
CTCP_WINDOW = 10  # ...in this many seconds, so nobody can use you to flood a server

ANSWER_WAIT = 120  # seconds: an answer later than this was not asked for, as far as we know
MAX_REQUEST = 20  # the longest request name, such as CLIENTINFO
NOT_ASKED = ("DCC",)  # file transfers and direct chats have /dcc, which checks what is offered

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
        self.asked: dict[str, float] = {}  # "name request" (irc_lower) -> when you asked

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
            "VERSION": "Simple IRC Client " + VERSION,
            "PING": argument[:100],
            "TIME": time.strftime("%a %b %d %H:%M:%S %Y"),
            "CLIENTINFO": "VERSION PING TIME CLIENTINFO",
        }
        if verb == "DCC":
            self.conn.dcc.on_request(nick, argument)
            return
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

    # ---- asking -----------------------------------------------------------------------

    def ask(self, target: str, verb: str, argument: str = "") -> bool:
        """Send target a CTCP request, such as VERSION. Returns True if it was sent."""
        conn = self.conn
        verb = verb.upper()
        if not verb.isalpha() or len(verb) > MAX_REQUEST:
            conn.add_message("A request is one word of letters, such as VERSION, PING or TIME.", speak=True)
            return False
        if verb in NOT_ASKED:
            conn.add_message("For file transfers and direct chats, use /dcc send or /dcc chat.", speak=True)
            return False
        if verb == "ACTION":
            conn.add_message("To do an action, type /me and the action.", speak=True)
            return False
        if verb == "PING":
            argument = f"{time.time():.3f}"
        argument = argument.replace("\x01", "").replace("\r", "").replace("\n", "").strip()
        if not conn.registered:
            conn.add_message("Not connected right now.", speak=True)
            return False
        conn.send_raw(f"PRIVMSG {target} :\x01{verb}{' ' + argument if argument else ''}\x01")
        remember(self.asked, irc_lower(f"{target} {verb}"), time.time())
        what = ASKED_FOR.get(verb, verb).replace("your ", "their ")
        conn.add_message(f"Pinged {target}." if verb == "PING" else f"Asked {target} for {what}.")
        return True

    def on_reply(self, nick: str, text: str) -> None:
        """A CTCP answer in a notice. Said out loud if you asked for it."""
        conn = self.conn
        body = text.strip("\x01")
        verb, _, answer = body.partition(" ")
        verb = verb.upper()
        if not conn.replaying:
            conn.fire_script_event("CTCPREPLY", nick=nick, chan="", target=nick, text=body)
        key = irc_lower(f"{nick} {verb}")
        asked_at = self.asked.pop(key, None)
        if asked_at is None or time.time() - asked_at > ANSWER_WAIT:
            conn.add_message(f"Reply from {nick or 'server'}: {body}")
            return
        conn.add_message(said_answer(nick, verb, answer.strip()), speak=True)


def said_answer(nick: str, verb: str, answer: str) -> str:
    """An answer you asked for, in plain words."""
    if verb == "PING":
        try:
            seconds = time.time() - float(answer)
        except ValueError:
            seconds = -1.0
        if 0 <= seconds < ANSWER_WAIT:
            return f"{nick} answered your ping in {seconds:.2f} seconds."
        return f"{nick} answered your ping."
    if not answer:
        return f"{nick} answered {verb} with nothing."
    if verb == "VERSION":
        return f"{nick} uses {answer}."
    if verb == "TIME":
        return f"{nick}'s time: {answer}."
    return f"{nick} answered {verb}: {answer}"
