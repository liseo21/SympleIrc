"""The slash commands that act on one server: joining and leaving channels,
nicknames, messages and kicks. The main window handles everything else."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import parse_channels

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

# The commands handled here. The main window passes these on to the active server.
CONNECTION_COMMANDS = (
    "join",
    "kick",
    "channel",
    "channels",
    "part",
    "nick",
    "msg",
    "me",
    "reconnect",
)


class ConnectionCommands:
    """Commands for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.table: dict[str, Callable[[str], None]] = {
            "join": self.join,
            "kick": self.kick,
            "channel": self.channel,
            "channels": self.channels,
            "part": self.part,
            "nick": self.nick,
            "msg": self.msg,
            "me": self.me,
            "reconnect": self.reconnect,
        }

    def handle(self, command: str, argument: str) -> bool:
        """Run a command on this server. Returns True if it was one of ours."""
        run = self.table.get(command)
        if run is None:
            return False
        run(argument)
        return True

    def usage(self, text: str) -> None:
        self.conn.add_message(text, speak=True)

    def join(self, argument: str) -> None:
        if not argument:
            self.usage("Usage: /join #channel")
            return
        words = argument.split()
        channel = words[0]
        if channel[0] not in "#&":
            channel = "#" + channel
        key = words[1] if len(words) > 1 else ""
        self.conn.pending_switch = channel.lower()
        self.conn.send_raw("JOIN " + channel + (" " + key if key else ""))

    def kick(self, argument: str) -> None:
        conn = self.conn
        parts = argument.split(None, 1)
        if not parts:
            self.usage("Usage: /kick name reason")
            return
        if not conn.channel:
            self.usage("You are not in a channel.")
            return
        reason = parts[1] if len(parts) > 1 else ""
        conn.send_raw("KICK " + conn.channel + " " + parts[0] + (" :" + reason if reason else ""))

    def channel(self, argument: str) -> None:
        conn = self.conn
        if not argument:
            self.usage("Usage: /channel name")
            return
        wanted = parse_channels(argument)[0]
        match = [c for c in conn.joined if c.lower() == wanted.lower()]
        if not match:
            self.usage("You are not in " + wanted + ".")
            return
        conn.channel = match[0]
        conn.add_message("Now talking in " + match[0] + ".", speak=True)

    def channels(self, argument: str) -> None:
        conn = self.conn
        if not conn.joined:
            self.usage("You are not in any channel.")
            return
        conn.add_message(
            "You are in " + ", ".join(conn.joined) + ". Talking in " + (conn.channel or "none") + ".",
            speak=True,
        )

    def part(self, argument: str) -> None:
        channel = argument or self.conn.channel
        if not channel:
            self.usage("You are not in a channel.")
            return
        self.conn.send_raw("PART " + channel)

    def nick(self, argument: str) -> None:
        if not argument:
            self.usage("Usage: /nick newname")
            return
        self.conn.send_raw("NICK " + argument.split()[0])

    def msg(self, argument: str) -> None:
        target, _, message = argument.partition(" ")
        if not target or not message.strip():
            self.usage("Usage: /msg name message")
            return
        self.conn.send_raw("PRIVMSG " + target + " :" + message.strip())
        self.conn.add_message("You to " + target + ": " + message.strip())

    def me(self, argument: str) -> None:
        conn = self.conn
        if not conn.channel:
            self.usage("You are not in a channel.")
            return
        if not argument:
            self.usage("Usage: /me does something")
            return
        conn.send_raw("PRIVMSG " + conn.channel + " :\x01ACTION " + argument + "\x01")
        conn.add_message(conn.channel_label(conn.channel, "* " + conn.nick + " " + argument))

    def reconnect(self, argument: str) -> None:
        if not self.conn.running:
            self.usage("This server is not connected. Type /connect to connect it.")
        else:
            self.conn.request_reconnect("manual")
