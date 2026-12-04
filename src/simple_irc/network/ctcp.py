"""Answering CTCP requests. These are how clients ask each other things, such as
which program they are using. Replies go back as notices. They are only shown
quietly in the list, and never spoken, so they do not interrupt you."""

import time

from simple_irc.app_info import VERSION

CTCP_LIMIT = 3         # at most this many replies...
CTCP_WINDOW = 10       # ...in this many seconds, so nobody can use you to flood a server

ASKED_FOR = {
    "VERSION": "your client version",
    "PING": "a ping",
    "TIME": "your time",
    "CLIENTINFO": "your client details",
}


class CtcpMixin:
    """Replying to CTCP."""

    def allow_ctcp_reply(self):
        now = time.time()
        self.ctcp_times = [t for t in self.ctcp_times if now - t < CTCP_WINDOW]
        if len(self.ctcp_times) >= CTCP_LIMIT:
            return False
        self.ctcp_times.append(now)
        return True

    def handle_ctcp_request(self, nick, text):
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
            self.add_message("%s sent a request we do not answer: %s." % (nick, verb[:20]))
            return
        self.add_message("%s asked for %s." % (nick, ASKED_FOR[verb]))
        if self.allow_ctcp_reply():
            reply = replies[verb].replace("\r", "").replace("\n", "")
            self.send_raw("NOTICE %s :\x01%s %s\x01" % (nick, verb, reply))
