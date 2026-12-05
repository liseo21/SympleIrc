"""The friends list (release 1.5): /notify add bob, and you hear "bob is online"
and "bob went offline" on that server. F4, or /notify on its own, says who is
online now.

Where the server offers MONITOR (in its 005 reply), it is told who to watch,
and tells the program the moment they come or go (730 and 731). Elsewhere the
program asks with ISON once a minute, many names to a line (303).

When you connect, the first answer is said as one line: "Online now: bob,
carol." After that, each coming and going is said. The list itself is kept in
settings, for each server (ui/notify_support.py changes it)."""

from __future__ import annotations

import time
from collections import deque
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

ISON_EVERY = 60  # seconds between ISON questions, on servers without MONITOR
LINE_ROOM = 400  # characters of names in one MONITOR or ISON line


def in_lines(names: list[str], room: int = LINE_ROOM) -> list[list[str]]:
    """Names in groups that each fit on one line."""
    groups: list[list[str]] = []
    size = room + 1
    for name in names:
        if size + len(name) + 1 > room:
            groups.append([])
            size = 0
        groups[-1].append(name)
        size += len(name) + 1
    return groups


def together(names: list[str]) -> str:
    """bob, or bob and carol, or bob, carol and dave."""
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class Notify:
    """Who on your friends list is online, on one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.monitor: int | None = None  # the server's MONITOR limit (0 for none), or None without MONITOR
        self.online: dict[str, str] = {}  # irc_lower(nick) -> nick, as the server wrote it
        self.started = False
        self.first = True  # the first answer since connecting is said as one line
        self.asked_at = 0.0  # when ISON last asked
        self.asked: deque[list[str]] = deque()  # the names in each ISON not answered yet

    def names(self) -> list[str]:
        """Your friends list for this server, from settings."""
        server = self.conn.profile.id
        return [nick for where, nick in self.conn.frame.settings.notify_list if where == server]

    def watching(self, nick: str) -> bool:
        key = irc_lower(nick)
        return any(irc_lower(name) == key for name in self.names())

    # ---- starting, stopping and the clock -----------------------------------------------

    def server_features(self, token: str) -> None:
        """The MONITOR token in the server's 005 reply: MONITOR or MONITOR=100."""
        _, _, limit = token.partition("=")
        self.monitor = int(limit) if limit.isdigit() else 0

    def start(self) -> None:
        """The server has welcomed you and said what it offers: start watching."""
        self.started, self.first = True, True
        self.online.clear()
        self.asked.clear()
        names = self.names()
        if not names:
            return
        if self.monitor is not None:
            if self.monitor and len(names) > self.monitor:
                self.conn.add_message(
                    f"This server watches at most {self.monitor} people for you, so only the first "
                    f"{self.monitor} on your friends list are watched."
                )
                names = names[: self.monitor]
            for group in in_lines(names):
                self.conn.send_raw("MONITOR + " + ",".join(group))
        else:
            self.ask()

    def stop(self) -> None:
        """The connection ended. Who is online is not known until it is back."""
        self.started = False
        self.online.clear()
        self.asked.clear()
        self.monitor = None

    def tick(self) -> None:
        """Called now and then on the network thread: ask again, without MONITOR."""
        if self.started and self.monitor is None and time.time() - self.asked_at >= ISON_EVERY:
            self.ask()

    def ask(self) -> None:
        names = self.names()
        self.asked_at = time.time()
        if not names or self.asked:
            return  # nothing to ask, or the last question is still unanswered
        for group in in_lines(names):
            self.asked.append(group)
            self.conn.send_raw("ISON " + " ".join(group))

    # ---- you change the list ---------------------------------------------------------

    def added(self, nick: str) -> None:
        if not self.started:
            return
        if self.monitor is not None:
            self.conn.send_raw("MONITOR + " + nick)
        else:
            self.asked_at = 0.0
            self.ask()

    def removed(self, nick: str) -> None:
        self.online.pop(irc_lower(nick), None)
        if self.started and self.monitor is not None:
            self.conn.send_raw("MONITOR - " + nick)

    # ---- what the server says ----------------------------------------------------------

    def on_online(self, targets: str) -> None:
        """730: people on your list are online: nick!user@host,nick2!user@host."""
        nicks = [target.split("!", 1)[0] for target in targets.split(",") if target.strip()]
        self.came([nick for nick in nicks if nick])

    def on_offline(self, targets: str) -> None:
        """731: people on your list are not online."""
        nicks = [target.split("!", 1)[0] for target in targets.split(",") if target.strip()]
        self.went([nick for nick in nicks if nick])

    def on_ison(self, text: str) -> None:
        """303: which of the names asked about are online."""
        asked = self.asked.popleft() if self.asked else self.names()
        here = {irc_lower(nick): nick for nick in text.split()}
        self.came([here[irc_lower(nick)] for nick in asked if irc_lower(nick) in here])
        self.went([nick for nick in asked if irc_lower(nick) not in here])

    def on_full(self) -> None:
        """734: the server will not watch any more people."""
        self.conn.add_message("The server will not watch any more people on your friends list.", speak=True)

    def came(self, nicks: list[str]) -> None:
        new = [nick for nick in nicks if irc_lower(nick) not in self.online and self.watching(nick)]
        for nick in new:
            self.online[irc_lower(nick)] = nick
        first, self.first = self.first, False
        if not new:
            return
        settings = self.conn.frame.settings
        if first:
            if settings.notify_first:
                self.conn.add_message(f"Friends online now: {together(new)}.", speak=True, sound="notify")
        else:
            are = "is" if len(new) == 1 else "are"
            self.tell(f"{together(new)} {are} online.")
        for nick in new:
            self.conn.fire_script_event("NOTIFY", nick=nick)

    def went(self, nicks: list[str]) -> None:
        gone = [self.online.pop(irc_lower(nick)) for nick in nicks if irc_lower(nick) in self.online]
        if self.first:
            self.first = False
            return
        if gone:
            self.tell(f"{together(gone)} went offline.")
        for nick in gone:
            self.conn.fire_script_event("UNOTIFY", nick=nick)

    def tell(self, text: str) -> None:
        """A friend came or went: said and heard, unless that is switched off in
        settings (Friends tab), when it is only shown."""
        if self.conn.frame.settings.notify_speak:
            self.conn.add_message(text, speak=True, sound="notify")
        else:
            self.conn.add_message(text)

    def changed(self, before: list[str]) -> None:
        """The list was changed in the settings window: watch the new names, stop the old."""
        now = self.names()
        keys_now = {irc_lower(nick) for nick in now}
        keys_before = {irc_lower(nick) for nick in before}
        for nick in before:
            if irc_lower(nick) not in keys_now:
                self.removed(nick)
        new = [nick for nick in now if irc_lower(nick) not in keys_before]
        if not (new and self.started):
            return
        if self.monitor is not None:
            for group in in_lines(new):
                self.conn.send_raw("MONITOR + " + ",".join(group))
        else:
            self.asked_at = 0.0
            self.ask()

    def summary(self) -> str:
        """What F4 says."""
        names = self.names()
        if not names:
            return "Your friends list for this server is empty. /notify add and a name adds someone."
        if not self.started:
            return "Not connected, so who is online is not known."
        online = sorted(self.online.values(), key=str.lower)
        offline = [nick for nick in names if irc_lower(nick) not in self.online]
        said = f"Online: {together(online)}." if online else "Nobody on your friends list is online."
        if offline and online:
            said += f" Not online: {together(offline)}."
        return said
