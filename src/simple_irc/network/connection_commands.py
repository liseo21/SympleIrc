"""The slash commands that act on one server: joining and leaving channels,
nicknames, messages and kicks. The main window handles everything else."""

from simple_irc.protocol.irc_protocol import parse_channels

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


class ConnectionCommandsMixin:
    """Commands for one server."""

    def handle_command(self, command: str, argument: str) -> bool:
        """Run a command on this server. Returns True if it was one of ours."""
        if command not in CONNECTION_COMMANDS:
            return False
        self.run_typed_command(command, argument)
        return True

    def run_typed_command(self, command: str, argument: str) -> None:
        if command == "join":
            if not argument:
                self.add_message("Usage: /join #channel", speak=True)
                return
            words = argument.split()
            channel = words[0]
            if channel[0] not in "#&":
                channel = "#" + channel
            key = words[1] if len(words) > 1 else ""
            self.pending_switch = channel.lower()
            self.send_raw("JOIN " + channel + (" " + key if key else ""))

        elif command == "kick":
            parts = argument.split(None, 1)
            if not parts:
                self.add_message("Usage: /kick name reason", speak=True)
                return
            if not self.channel:
                self.add_message("You are not in a channel.", speak=True)
                return
            reason = parts[1] if len(parts) > 1 else ""
            self.send_raw("KICK " + self.channel + " " + parts[0] + (" :" + reason if reason else ""))

        elif command == "channel":
            if not argument:
                self.add_message("Usage: /channel name", speak=True)
                return
            wanted = parse_channels(argument)[0]
            match = [c for c in self.joined if c.lower() == wanted.lower()]
            if not match:
                self.add_message("You are not in " + wanted + ".", speak=True)
                return
            self.channel = match[0]
            self.add_message("Now talking in " + match[0] + ".", speak=True)

        elif command == "channels":
            if not self.joined:
                self.add_message("You are not in any channel.", speak=True)
                return
            self.add_message(
                "You are in " + ", ".join(self.joined) + ". Talking in " + (self.channel or "none") + ".",
                speak=True,
            )

        elif command == "part":
            channel = argument or self.channel
            if not channel:
                self.add_message("You are not in a channel.", speak=True)
                return
            self.send_raw("PART " + channel)

        elif command == "nick":
            if not argument:
                self.add_message("Usage: /nick newname", speak=True)
                return
            self.send_raw("NICK " + argument.split()[0])

        elif command == "msg":
            target, _, message = argument.partition(" ")
            if not target or not message.strip():
                self.add_message("Usage: /msg name message", speak=True)
                return
            self.send_raw("PRIVMSG " + target + " :" + message.strip())
            self.add_message("You to " + target + ": " + message.strip())

        elif command == "me":
            if not self.channel:
                self.add_message("You are not in a channel.", speak=True)
                return
            if not argument:
                self.add_message("Usage: /me does something", speak=True)
                return
            self.send_raw("PRIVMSG " + self.channel + " :\x01ACTION " + argument + "\x01")
            self.add_message(self.channel_label(self.channel, "* " + self.nick + " " + argument))

        elif command == "reconnect":
            if not self.running:
                self.add_message("This server is not connected. Type /connect to connect it.", speak=True)
            else:
                self.request_reconnect("manual")
