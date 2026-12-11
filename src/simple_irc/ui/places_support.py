"""Where your typing goes, across all servers: the names list (Control+N),
the unread summary (Control+U and /unread), and jumping to the next place
with unread messages (Control+J). A place is a channel or a private
conversation."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.names_dialog import NamesDialog

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame


def ending(line: str) -> str:
    """A line read in a row with others: it ends in a full stop, unless it already ends a sentence."""
    line = line.rstrip()
    return line if line.endswith((".", "!", "?")) else line + "."


class Places:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def where(self, conn: ServerConnection, name: str) -> str:
        """A place's name, with its server's in front when there is more than one."""
        return f"{conn.name}, {name}" if len(self.frame.connections) > 1 else name

    # ---- unread messages ----------------------------------------------------------

    def unread_list(self) -> list[tuple[ServerConnection, int, int, str]]:
        """(server, how many, how many mention you, place) for every place with unread
        messages: places that mention you first, then the active server's."""
        found = []
        for conn in self.frame.connections:
            for count, mentioned, name in list(conn.unread.values()):
                found.append((conn, count, mentioned, name))
        active = self.frame.active
        found.sort(key=lambda item: (item[2] == 0, item[0] is not active))
        return found

    def summary(self) -> None:
        """Control+U and /unread: how many messages are waiting, and where."""
        found = self.unread_list()
        if not found:
            self.say("Nothing unread.")
            return
        parts = []
        for conn, count, mentioned, name in found:
            mention = f", {mentioned} mentioning you" if mentioned else ""
            parts.append(f"{self.where(conn, name)}: {count} new{mention}")
        self.say("Unread. " + ". ".join(parts) + ". Control J goes to the first.")

    def jump(self) -> None:
        """Control+J: go to the place with unread messages, mentions first."""
        found = self.unread_list()
        if not found:
            self.say("Nothing unread.")
            return
        conn, count, _, name = found[0]
        lines = conn.unread_lines.get(irc_lower(name), [])
        if conn is not self.frame.active:
            self.frame.servers.active = conn
        conn.switch_to(name, quiet=True)  # this says how many itself
        text = f"Now talking in {self.where(conn, name)}. It had {count} new"
        if self.frame.settings.jump_first_unread:  # release 4.66: read them at your own pace
            first = self.frame.review.first_unread(conn, name, count)
            if first is not None:
                self.say(f"{text}. The first: {first}")
                return
        if not lines:
            self.say(text + ".")
        elif count > len(lines):
            self.say(f"{text}. The latest {len(lines)}: " + " ".join(ending(line) for line in lines))
        else:
            self.say(f"{text}: " + " ".join(ending(line) for line in lines))

    # ---- the names list ---------------------------------------------------------------

    def show_names(self) -> None:
        """Control+N: who is in the channel you are talking in."""
        frame = self.frame
        conn = frame.active
        if conn is None:
            self.say("No server is set up.")
            return
        channel = conn.channel
        if not channel or channel[:1] not in ("#", "&"):
            self.say("You are not talking in a channel, so there is no names list.")
            return
        names = conn.members.names(channel)
        if not names:
            self.say(f"The names list for {channel} has not arrived yet.")
            return
        dialog = NamesDialog(frame, channel, names, conn.members.marks)
        try:
            if dialog.ShowModal() != wx.ID_OK or dialog.chosen is None:
                return
            nick, action = dialog.chosen, dialog.action
        finally:
            dialog.Destroy()
            frame.input_box.SetFocus()
        if action == "query":
            conn.handle_command("query", nick)
        elif action == "message":
            frame.people.message(nick)
        elif action == "whois":
            conn.handle_command("whois", nick)
        else:
            box = frame.input_box
            text = box.GetValue()
            box.SetValue(f"{nick}: " if not text else f"{text.rstrip()} {nick} ")
            box.SetInsertionPointEnd()
