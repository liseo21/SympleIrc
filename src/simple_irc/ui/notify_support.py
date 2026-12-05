"""/notify: the friends list (release 1.5), for the server you are on.

    /notify             who on your list is online (F4)
    /notify add bob     tell you when bob comes online and goes offline
    /notify remove bob  stop
    /notify list        everyone on your list for this server

The people list's menu has "Tell me when they come and go", which is /notify add.
Watching is done by network/notify.py; this keeps the list in settings."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.network.notify import together
from simple_irc.protocol.irc_protocol import irc_lower, nick_problem
from simple_irc.settings.settings_store import MAX_NOTIFY

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

USAGE = "Usage: /notify, /notify add name, /notify remove name, or /notify list"
NOT_SAVED = " This could not be saved."


class NotifySupport:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def command(self, argument: str, connection: ServerConnection | None = None) -> None:
        conn = connection or self.frame.servers.active
        if conn is None:
            self.say("No server is set up. Press Control+comma to add one.")
            return
        action, _, rest = argument.strip().partition(" ")
        action, nick = action.lower(), rest.strip().split(" ")[0].lstrip("@+%&~")
        if action == "":
            self.say(conn.notify.summary())
        elif action == "list":
            names = conn.notify.names()
            if names:
                self.say(f"Your friends list on {conn.name}: {together(names)}.")
            else:
                self.say(conn.notify.summary())
        elif action in ("add", "remove", "del", "delete") and nick:
            self.change(conn, nick, action == "add")
        else:
            self.say(USAGE)

    def change(self, conn: ServerConnection, nick: str, add: bool) -> None:
        on_list = conn.notify.watching(nick)
        if add:
            problem = nick_problem(nick)
            if problem:
                self.say(problem)
                return
            if on_list:
                self.say(f"{nick} is already on your friends list.")
                return
            if len(conn.notify.names()) >= MAX_NOTIFY:
                self.say(f"Your friends list on {conn.name} is full, at {MAX_NOTIFY} names.")
                return
        elif not on_list:
            self.say(f"{nick} is not on your friends list.")
            return
        written = nick if add else next(n for n in conn.notify.names() if irc_lower(n) == irc_lower(nick))
        note = "" if self.frame.set_notify(conn.profile.id, nick, add) else NOT_SAVED
        if add:
            conn.notify.added(nick)
            self.say(f"You will hear when {nick} comes online or goes offline on {conn.name}.{note}")
        else:
            conn.notify.removed(written)
            self.say(f"{written} is off your friends list.{note}")
