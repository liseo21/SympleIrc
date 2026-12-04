"""What happens when you press Enter in the typing box, and the slash commands
that belong to the whole program. Commands that act on one server (join, part,
nick ...) are in connection_commands.py."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import wx

from simple_irc.network.connection_commands import CONNECTION_COMMANDS

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

logger = logging.getLogger(__name__)


class TypedCommandsMixin:
    """Handling what you type."""

    def on_enter(self, event: wx.CommandEvent) -> None:
        text = self.input_box.GetValue().strip()
        if not text:
            return
        self.input_box.Clear()
        if text.startswith("/"):
            self.handle_command(text)
            return
        conn = self.active
        if conn is None:
            self.add_message("No server is set up. Press Control+comma to add one.", speak=True)
            return
        if self.scripts is not None:
            ctx = {
                "nick": conn.nick,
                "chan": conn.channel or "",
                "target": conn.channel or "",
                "text": text,
                "server": conn.name,
            }
            if self.run_script_event("INPUT", ctx):
                return  # a script used halt, so this is not sent
        if not conn.connected:
            conn.add_message("Not connected, so that was not sent.", speak=True)
        elif conn.channel:
            conn.send_raw("PRIVMSG " + conn.channel + " :" + text)
            conn.add_message(conn.channel_label(conn.channel, "You: " + text))
        else:
            conn.add_message("You are not in a channel. Type /join and a channel name.", speak=True)

    def handle_command(self, text: str, connection: ServerConnection | None = None) -> None:
        """Run a slash command. connection is the server it is for, which is
        the active server unless a script says otherwise."""
        pieces = text[1:].split(" ", 1)
        command = pieces[0].lower()
        argument = pieces[1].strip() if len(pieces) > 1 else ""

        if command == "settings":
            self.open_settings()

        elif command == "quit":
            self.Close()

        elif command == "help":
            self.add_message(
                "Commands: /join channel, /part, /nick newname, /msg name message, "
                "/me action, /quit. Anything else you type is sent to the channel. "
                "Control 1 to 9 repeat the latest messages. Control 0 repeats the last mention. "
                "Control up and down step through everything printed. "
                "Control left and right step through messages from other people. "
                "Control comma, or slash settings, opens the settings window. "
                "Slash channel name switches where you type. Slash channels lists your channels. "
                "Slash reconnect connects again. Slash join channel key joins a channel with a key. "
                "Slash kick name reason removes someone, if you are an operator. "
                "Slash servers lists your servers. Slash server name switches to one, "
                "and Control Page Up and Page Down go to the previous and next server. "
                "Slash connect and slash disconnect start and stop a server. "
                "To sign in to a server, put your login name and password in its settings. "
                "Control L lists the links people have posted, and you can copy one or open it. "
                "Control Shift C copies the newest link. "
                "Slash copylink and slash openlink take a number, so slash copylink 2 is the second newest. "
                "Slash scripts lists your scripts. Slash load, unload and reload manage them. "
                "Sounds and quiet mode are in settings.",
                speak=True,
            )

        elif command in ("servers", "server", "connect", "disconnect"):
            self.server_command(command, argument)

        elif command in ("links", "copylink", "openlink"):
            self.link_command(command, argument)

        elif command in ("load", "unload", "reload", "scripts"):
            self.script_command(command, argument)

        else:
            conn = connection or self.active
            if command in CONNECTION_COMMANDS:
                if conn is None:
                    self.add_message("No server is set up. Press Control+comma to add one.", speak=True)
                else:
                    conn.handle_command(command, argument)
            elif self.scripts is not None and self.scripts.has_alias(command):
                try:
                    with self.in_server(conn):
                        self.scripts.run_alias_from_user(command, argument)
                except Exception as error:
                    logger.error("Script engine problem: %r", error)
                    self.add_message("A script caused a problem and was stopped: " + str(error), speak=True)
            else:
                self.add_message("Unknown command. Type /help for the list.", speak=True)
