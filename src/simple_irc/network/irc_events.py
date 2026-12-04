"""What happens when the server says something: messages, joins, parts, kicks,
invites, nickname changes and errors."""

from simple_irc.network.sasl_login import SignIn
from simple_irc.protocol.irc_protocol import JOIN_FAILURES, is_ctcp_request, parse_line


class EventsMixin:
    """Reacting to each line from the server."""

    def channel_label(self, channel: str | None, text: str) -> str:
        """Put the channel name in front of a message when it helps.
        By default that is only once you are in more than one channel."""
        if not channel or channel[0] not in "#&":
            return text
        if self.frame.settings.always_label or len(self.joined) > 1:
            return channel.lstrip("#&") + ", " + text
        return text

    def drop_channel(self, where: str) -> None:
        """You are no longer in this channel. If it was the one you were
        typing to, move to another one you are still in."""
        self.joined = [c for c in self.joined if c.lower() != where.lower()]
        if self.channel and self.channel.lower() == where.lower():
            self.channel = self.joined[-1] if self.joined else None
            if self.channel:
                self.add_message("Now talking in " + self.channel + ".", speak=True)

    def handle_line(self, line: str) -> None:
        nick, command, params = parse_line(line)

        if command == "PING":
            self.send_raw("PONG :" + (params[0] if params else ""))

        elif command == "001":
            self.registered = True
            self.connected = True
            self.cap_state = SignIn.DONE
            self.log("Welcomed by the server as " + self.nick)
            self.add_message("Connected as " + self.nick + ".", speak=True, sound="connect")
            for channel in self.rejoin:
                self.send_raw("JOIN " + channel)
            self.fire_script_event("CONNECT")

        elif command == "433":
            self.nick = self.nick + "_"
            self.add_message("That nickname is taken. Trying " + self.nick + ".")
            self.send_raw("NICK " + self.nick)

        elif command == "JOIN":
            who = nick
            where = params[0] if params else ""
            if who.lower() == self.nick.lower():
                if where.lower() not in [c.lower() for c in self.joined]:
                    self.joined.append(where)
                if where.lower() == self.pending_switch:
                    # The channel you asked for, or were typing to before a reconnect.
                    self.channel = where
                    self.pending_switch = None
                elif self.channel is None:
                    # Nothing chosen yet, so use this one for now.
                    self.channel = where
                self.add_message("You joined " + where + ".", speak=True)
            else:
                self.add_message(
                    who + " joined " + where + ".",
                    speak=True,
                    sound="join",
                    skippable=True,
                )
            self.fire_script_event("JOIN", nick=who, chan=where, target=where, text="")

        elif command == "PART":
            where = params[0] if params else ""
            if nick.lower() == self.nick.lower():
                self.add_message("You left " + where + ".", speak=True)
                self.drop_channel(where)
            else:
                self.add_message(
                    nick + " left " + where + ".",
                    speak=True,
                    sound="leave",
                    skippable=True,
                )
            self.fire_script_event("PART", nick=nick, chan=where, target=where, text="")

        elif command == "KICK" and len(params) >= 2:
            channel, victim = params[0], params[1]
            reason = params[2] if len(params) > 2 else ""
            if reason.lower() == nick.lower():
                reason = ""  # many servers just repeat the kicker's name
            tail = (": " + reason) if reason else "."
            if victim.lower() == self.nick.lower():
                self.add_message(
                    "You were kicked from " + channel + " by " + nick + tail,
                    speak=True,
                    mention=True,
                    sound="disconnect",
                )
                self.drop_channel(channel)
            else:
                self.add_message(
                    victim + " was kicked from " + channel + " by " + nick + tail,
                    speak=True,
                    sound="leave",
                    skippable=True,
                )
            self.fire_script_event(
                "KICK",
                nick=nick,
                chan=channel,
                target=channel,
                knick=victim,
                reason=reason,
                text=reason,
            )

        elif command == "INVITE" and len(params) >= 2:
            self.add_message(
                nick + " invited you to " + params[1] + ". Type /join " + params[1] + " to go in.",
                speak=True,
                mention=True,
                sound="private",
            )
            self.fire_script_event("INVITE", nick=nick, chan=params[1], target=params[1], text="")

        elif command in JOIN_FAILURES and len(params) >= 2:
            channel = params[1]
            if self.pending_switch == channel.lower():
                self.pending_switch = None
            self.add_message(
                "Could not join "
                + channel
                + ": "
                + JOIN_FAILURES[command]
                + ". The server said: "
                + params[-1],
                speak=True,
            )

        elif command == "NICK" and params:
            new_nick = params[0]
            if nick.lower() == self.nick.lower():
                self.nick = new_nick
                self.add_message("You are now known as " + new_nick + ".", speak=True)
            else:
                self.add_message(
                    nick + " is now known as " + new_nick + ".",
                    speak=True,
                    skippable=True,
                )
            self.fire_script_event("NICK", nick=nick, newnick=new_nick, text="")

        elif command == "QUIT":
            self.add_message(nick + " quit.", speak=True, sound="leave", skippable=True)
            self.fire_script_event("QUIT", nick=nick, text=params[0] if params else "")

        elif command == "CAP" and len(params) >= 2:
            self.handle_cap(params)

        elif command == "AUTHENTICATE" and params:
            self.handle_authenticate(params[0])

        elif command in ("903", "904", "905", "906", "907"):
            self.handle_login_result(command, params)

        elif command == "421" and len(params) >= 2 and params[1].upper() == "CAP":
            self.handle_unknown_cap(params)

        # CTCP requests are answered quietly. They are not chat.
        elif command == "PRIVMSG" and len(params) >= 2 and is_ctcp_request(params[1]):
            self.handle_ctcp_request(nick, params[1])

        elif command == "NOTICE" and len(params) >= 2 and params[1].startswith("\x01"):
            reply = params[1].strip("\x01")
            self.add_message(f"Reply from {nick or 'server'}: {reply}")

        elif command == "PRIVMSG" and len(params) >= 2:
            text = params[1]
            private = params[0].lower() == self.nick.lower()
            mention = private or (self.nick.lower() in text.lower())
            is_action = text.startswith("\x01ACTION ")
            if is_action:
                text = text[len("\x01ACTION ") :].rstrip("\x01")
                line = "* " + nick + " " + text
            else:
                line = nick + ": " + text
            line = "Private message from " + line if private else self.channel_label(params[0], line)
            if private:
                sound = "private"
            elif mention:
                sound = "mention"
            else:
                sound = "message"
            self.add_message(
                line,
                speak=True,
                chat=True,
                mention=mention,
                sound=sound,
                skippable=not mention,
            )
            in_channel = params[0][:1] in ("#", "&")
            self.note_links(text, nick, params[0] if in_channel else "private message")
            self.fire_script_event(
                "ACTION" if is_action else "TEXT",
                nick=nick,
                chan=params[0] if in_channel else "",
                target=params[0] if in_channel else nick,
                text=text,
            )

        elif command == "NOTICE" and len(params) >= 2:
            # Notices from people and services (like NickServ) are spoken.
            # Notices from the server itself (the name has a dot in it, like
            # irc.libera.chat) go in the list but stay quiet.
            who = nick if nick else "server"
            is_server = "." in who
            self.add_message(
                "Notice from " + who + ": " + params[1],
                speak=not is_server,
                chat=not is_server,
                sound=None if is_server else "message",
            )
            if not is_server:
                in_channel = params[0][:1] in ("#", "&")
                self.note_links(params[1], nick, params[0] if in_channel else "private message")
                self.fire_script_event(
                    "NOTICE",
                    nick=nick,
                    chan=params[0] if in_channel else "",
                    target=params[0] if in_channel else nick,
                    text=params[1],
                )

        elif command == "332" and len(params) >= 3:
            self.add_message("Topic for " + params[1] + ": " + params[2], speak=True)
            self.note_links(params[2], "the topic", params[1])

        elif command.isdigit() and command[0] in "45" and len(params) >= 2:
            # Server error replies, for example "no such nick" or "cannot join".
            self.add_message("Server message: " + params[-1], speak=True)
