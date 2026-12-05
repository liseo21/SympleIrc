"""What happens when the server says something: messages, joins, parts, kicks,
invites, nickname changes and errors.

Each command the server can send has its own method, looked up in a table."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

from simple_irc.network.sasl_login import SignInStage
from simple_irc.protocol.irc_protocol import JOIN_FAILURES, irc_lower, is_ctcp_request
from simple_irc.protocol.message import Message

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection


# What an ignored person sends that is hidden: messages, actions, notices,
# CTCP requests (which are not answered either), and invites. Joining, leaving
# and nickname changes are still shown, so you know who is in the channel.
IGNORABLE = frozenset({"PRIVMSG", "NOTICE", "INVITE"})


def in_channel(target: str) -> bool:
    return target[:1] in ("#", "&")


# The lines that make up a /whois reply, gathered and read as one message at 318.
WHOIS_PARTS = ("311", "312", "313", "317", "319", "330", "671")


def how_long(seconds: int) -> str:
    """Seconds in words, roughly: "40 seconds", "5 minutes", "3 hours"."""
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = seconds // size
            return f"{count} {unit}{'' if count == 1 else 's'}"
    return f"{seconds} second{'' if seconds == 1 else 's'}"


class EventHandler:
    """Reacting to each line from one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.whois: dict[str, list[str]] = {}  # the parts of a /whois reply, until it ends
        self.away_said: dict[str, str] = {}  # the last away message heard from each person
        self.table: dict[str, Callable[[Message], None]] = {
            "PING": self.on_ping,
            "001": self.on_welcome,
            "433": self.on_nick_taken,
            "437": self.on_nick_taken,  # nickname unavailable for now
            "432": self.on_bad_nick,
            "ERROR": self.on_error,
            "JOIN": self.on_join,
            "PART": self.on_part,
            "KICK": self.on_kick,
            "INVITE": self.on_invite,
            "NICK": self.on_nick,
            "QUIT": self.on_quit,
            "CAP": self.on_cap,
            "AUTHENTICATE": self.on_authenticate,
            "421": self.on_unknown_command,
            "PRIVMSG": self.on_privmsg,
            "NOTICE": self.on_notice,
            "332": self.on_topic,
            "331": self.on_no_topic,
            "TOPIC": self.on_topic_change,
            "005": self.on_server_features,
            "353": self.on_names,
            "366": self.on_names_end,
            "MODE": self.on_mode,
            "324": self.on_channel_modes,
            "341": self.on_inviting,
            "301": self.on_away_reply,
            "305": self.on_back,
            "306": self.on_away,
            "318": self.on_whois_end,
        }
        for number in WHOIS_PARTS:
            self.table[number] = self.on_whois_part
        for number in ("903", "904", "905", "906", "907"):
            self.table[number] = self.on_login_result
        for number in JOIN_FAILURES:
            self.table[number] = self.on_join_failure

    def handle(self, message: Message) -> None:
        nick = message.nick
        # A name with a dot in it is a server (nicknames cannot have dots), and is never ignored.
        if message.command in IGNORABLE and nick and "." not in nick and self.conn.is_ignored(nick):
            return  # someone on your ignore list: not shown, not spoken, no script, no reply
        handler = self.table.get(message.command)
        if handler is not None:
            handler(message)
        elif message.is_error_reply:
            self.on_server_error(message)

    # ---- small helpers ------------------------------------------------------

    def is_me(self, nick: str) -> bool:
        return nick.lower() == self.conn.nick.lower()

    def drop_channel(self, where: str) -> None:
        """You are no longer in this channel. If it was the one you were
        typing to, move to another one you are still in."""
        conn = self.conn
        conn.joined = [c for c in conn.joined if c.lower() != where.lower()]
        if conn.channel and conn.channel.lower() == where.lower():
            conn.channel = conn.joined[-1] if conn.joined else None
            if conn.channel:
                conn.add_message("Now talking in " + conn.channel + ".", speak=True)

    # ---- connecting -----------------------------------------------------------

    def on_ping(self, message: Message) -> None:
        self.conn.send_raw("PONG :" + message.param(0))

    def on_welcome(self, message: Message) -> None:
        conn = self.conn
        conn.registered = True
        conn.connected = True
        conn.sign_in.stage = SignInStage.DONE
        # The server says which nickname you got. It can differ from the one
        # asked for, for example when the server cut it to its length limit.
        conn.nick = message.param(0) or conn.nick
        conn.log("Welcomed by the server as " + conn.nick)
        conn.add_message("Connected as " + conn.nick + ".", speak=True, sound="connect")
        if conn.pending_switch and not in_channel(conn.pending_switch):
            # You were typing to a private conversation before reconnecting: carry on there.
            found = conn.find_place(conn.pending_switch)
            if found:
                conn.channel = found
            conn.pending_switch = None
        for channel in conn.rejoin:
            conn.send_raw("JOIN " + channel)
        conn.fire_script_event("CONNECT")

    def on_nick_taken(self, message: Message) -> None:
        conn = self.conn
        if conn.registered:
            # You asked for a new nickname with /nick and someone has it.
            # You keep the one you have.
            wanted = message.param(1) or "That nickname"
            conn.add_message(f"{wanted} is taken. You are still {conn.nick}.", speak=True)
            return
        # Still connecting: try the same name with _ on the end.
        rejected = message.param(1) or conn.nick
        if len(rejected) < len(conn.nick):
            # The server cut the name short, so adding _ would be cut off again.
            conn.nick_limit = len(rejected)
        conn.nick_tries += 1
        nick = conn.nick + "_"
        if conn.nick_limit and len(nick) > conn.nick_limit:
            number = str(conn.nick_tries)
            nick = conn.profile.nick[: conn.nick_limit - len(number)] + number
        conn.nick = nick
        conn.add_message("That nickname is taken. Trying " + conn.nick + ".")
        conn.send_raw("NICK " + conn.nick)

    def on_bad_nick(self, message: Message) -> None:
        """The server does not allow that nickname at all."""
        conn = self.conn
        rejected = message.param(1) or conn.nick
        reason = message.params[-1] if len(message.params) >= 3 else "it is not allowed"
        if conn.registered:
            conn.add_message(
                f"Cannot use the nickname {rejected}: {reason}. You are still {conn.nick}.", speak=True
            )
            return
        # Still connecting: use a guest name, so you can get in and type /nick.
        conn.nick = "Guest" + str(random.randint(1000, 9999))
        conn.add_message(
            f"The server does not accept the nickname {rejected}: {reason}. Trying {conn.nick}. "
            "Change the nickname with /server.",
            speak=True,
        )
        conn.send_raw("NICK " + conn.nick)

    def on_error(self, message: Message) -> None:
        """The server is about to close the connection, and says why."""
        reason = message.param(0) or "no reason given"
        self.conn.server_said = reason
        self.conn.log("The server closed the connection: " + reason)

    def on_cap(self, message: Message) -> None:
        if len(message.params) >= 2:
            self.conn.sign_in.on_cap(message.params)

    def on_authenticate(self, message: Message) -> None:
        if message.params:
            self.conn.sign_in.on_authenticate(message.params[0])

    def on_login_result(self, message: Message) -> None:
        self.conn.sign_in.on_result(message.command, message.params)

    def on_unknown_command(self, message: Message) -> None:
        if len(message.params) >= 2 and message.params[1].upper() == "CAP":
            self.conn.sign_in.on_unknown_cap()
        else:
            self.on_server_error(message)

    # ---- channels -------------------------------------------------------------

    def on_join(self, message: Message) -> None:
        conn = self.conn
        who = message.nick
        where = message.param(0)
        conn.members.joined(where, who)
        if self.is_me(who):
            if where.lower() not in [c.lower() for c in conn.joined]:
                conn.joined.append(where)
            if where.lower() == conn.pending_switch:
                # The channel you asked for, or were typing to before a reconnect.
                conn.channel = where
                conn.pending_switch = None
            elif conn.channel is None:
                # Nothing chosen yet, so use this one for now.
                conn.channel = where
            conn.add_message("You joined " + where + ".", speak=True, where=where)
        else:
            conn.add_message(
                who + " joined " + where + ".", speak=True, sound="join", skippable=True, place=where
            )
        conn.fire_script_event("JOIN", nick=who, chan=where, target=where, text="")

    def on_part(self, message: Message) -> None:
        conn = self.conn
        nick = message.nick
        where = message.param(0)
        if self.is_me(nick):
            conn.add_message("You left " + where + ".", speak=True, where=where)
            self.drop_channel(where)
            conn.members.forget(where)
        else:
            conn.members.left(where, nick)
            conn.add_message(
                nick + " left " + where + ".", speak=True, sound="leave", skippable=True, place=where
            )
        conn.fire_script_event("PART", nick=nick, chan=where, target=where, text="")

    def on_kick(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        nick = message.nick
        channel, victim = message.params[0], message.params[1]
        reason = message.param(2)
        if reason.lower() == nick.lower():
            reason = ""  # many servers just repeat the kicker's name
        tail = (": " + reason) if reason else "."
        if self.is_me(victim):
            conn.add_message(
                "You were kicked from " + channel + " by " + nick + tail,
                speak=True,
                mention=True,
                sound="disconnect",
            )
            self.drop_channel(channel)
            conn.members.forget(channel)
        else:
            conn.members.left(channel, victim)
            conn.add_message(
                victim + " was kicked from " + channel + " by " + nick + tail,
                speak=True,
                sound="leave",
                skippable=True,
                place=channel,
            )
        conn.fire_script_event(
            "KICK", nick=nick, chan=channel, target=channel, knick=victim, reason=reason, text=reason
        )

    def on_invite(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        nick, channel = message.nick, message.params[1]
        self.conn.add_message(
            nick + " invited you to " + channel + ". Type /join " + channel + " to go in.",
            speak=True,
            mention=True,
            sound="private",
        )
        self.conn.fire_script_event("INVITE", nick=nick, chan=channel, target=channel, text="")

    def on_join_failure(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        channel = message.params[1]
        if conn.pending_switch == channel.lower():
            conn.pending_switch = None
        conn.add_message(
            "Could not join "
            + channel
            + ": "
            + JOIN_FAILURES[message.command]
            + ". The server said: "
            + message.params[-1],
            speak=True,
        )

    def on_topic(self, message: Message) -> None:
        if len(message.params) < 3:
            return
        channel, topic = message.params[1], message.params[2]
        self.conn.add_message("Topic for " + channel + ": " + topic, speak=True, where=channel)
        self.conn.note_links(topic, "the topic", channel)

    def on_no_topic(self, message: Message) -> None:
        if len(message.params) >= 2:
            self.conn.add_message(
                "No topic is set for " + message.params[1] + ".", speak=True, where=message.params[1]
            )

    def on_topic_change(self, message: Message) -> None:
        if not message.params:
            return
        conn = self.conn
        channel, topic = message.params[0], message.param(1)
        who = "You" if self.is_me(message.nick) else message.nick
        if topic:
            conn.add_message(f"{who} changed the topic of {channel} to: {topic}", speak=True, place=channel)
            conn.log_chat(channel, f"{message.nick} changed the topic to: {topic}")
            conn.note_links(topic, message.nick, channel)
        else:
            conn.add_message(f"{who} cleared the topic of {channel}.", speak=True, place=channel)

    def on_server_features(self, message: Message) -> None:
        """005: what this server supports. Only the marks for ranks are used."""
        for token in message.params[1:-1]:
            if token.startswith("PREFIX="):
                self.conn.members.set_prefixes(token[len("PREFIX=") :])

    def on_names(self, message: Message) -> None:
        """353: some of the people in a channel. Kept for the names list, not shown."""
        if len(message.params) >= 3:
            self.conn.members.add_names(message.params[-2], message.params[-1])

    def on_names_end(self, message: Message) -> None:
        if len(message.params) >= 2:
            self.conn.members.end_names(message.params[1])

    def on_mode(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        target, changes = message.params[0], " ".join(message.params[1:])
        who = message.nick or "The server"
        if in_channel(target):
            conn.members.mode(target, message.params[1], list(message.params[2:]))
            conn.add_message(
                f"{who} sets mode {changes} on {target}.", speak=True, skippable=True, place=target
            )
        else:
            # Your own modes, which servers set as you connect: shown, not spoken.
            conn.add_message(f"Your modes changed: {changes}.")

    def on_channel_modes(self, message: Message) -> None:
        """324: the reply to /mode on its own."""
        if len(message.params) >= 3:
            modes = " ".join(message.params[2:])
            self.conn.add_message(f"Modes for {message.params[1]}: {modes}", speak=True)

    def on_inviting(self, message: Message) -> None:
        """341: the server has passed on your /invite."""
        if len(message.params) >= 3:
            self.conn.add_message(f"Invited {message.params[1]} to {message.params[2]}.", speak=True)

    def on_away_reply(self, message: Message) -> None:
        """301: someone you messaged or asked about is away."""
        if len(message.params) < 3:
            return
        nick, text = message.params[1], message.params[2]
        if irc_lower(nick) in self.whois:
            self.whois[irc_lower(nick)].append("away: " + text)
            return
        # Servers say this after every message you send them, so it is spoken
        # only when it is new.
        new = self.away_said.get(irc_lower(nick)) != text
        self.away_said[irc_lower(nick)] = text
        self.conn.add_message(f"{nick} is away: {text}", speak=new)

    def on_back(self, message: Message) -> None:
        self.conn.add_message("You are no longer marked as away.", speak=True)

    def on_away(self, message: Message) -> None:
        self.conn.add_message("You are marked as away. Type /away on its own when you are back.", speak=True)

    def on_whois_part(self, message: Message) -> None:
        """One line of a /whois reply: gathered, then read as one message at the end."""
        params = message.params
        if len(params) < 3:
            return
        nick = params[1]
        parts = self.whois.setdefault(irc_lower(nick), [])
        command = message.command
        if command == "311" and len(params) >= 6:
            parts.insert(0, f"{params[2]}@{params[3]}, real name {params[5]}")
        elif command == "312":
            parts.append("on server " + params[2])
        elif command == "313":
            parts.append("a server operator")
        elif command == "317" and params[2].isdigit():
            parts.append("idle " + how_long(int(params[2])))
        elif command == "319":
            channels = [c.lstrip(self.conn.members.marks) for c in params[-1].split()]
            parts.append("in " + ", ".join(channels))
        elif command == "330":
            parts.append("signed in as " + params[2])
        elif command == "671":
            parts.append("using a secure connection")

    def on_whois_end(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        nick = message.params[1]
        parts = self.whois.pop(irc_lower(nick), [])
        if parts:
            self.conn.add_message(f"{nick}: " + ". ".join(parts) + ".", speak=True)

    # ---- people ---------------------------------------------------------------

    def on_nick(self, message: Message) -> None:
        if not message.params:
            return
        conn = self.conn
        nick, new_nick = message.nick, message.params[0]
        conn.members.renamed(nick, new_nick)
        conn.rename_place(nick, new_nick)
        if self.is_me(nick):
            conn.nick = new_nick
            conn.add_message("You are now known as " + new_nick + ".", speak=True)
        else:
            conn.add_message(nick + " is now known as " + new_nick + ".", speak=True, skippable=True)
        conn.fire_script_event("NICK", nick=nick, newnick=new_nick, text="")

    def on_quit(self, message: Message) -> None:
        nick = message.nick
        self.conn.members.quit(nick)
        self.conn.add_message(nick + " quit.", speak=True, sound="leave", skippable=True)
        self.conn.fire_script_event("QUIT", nick=nick, text=message.param(0))

    # ---- messages ---------------------------------------------------------------

    def on_privmsg(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        nick = message.nick
        target, text = message.params[0], message.params[1]
        if is_ctcp_request(text):
            # CTCP requests are answered quietly. They are not chat.
            conn.ctcp.on_request(nick, text)
            return
        private = self.is_me(target)
        mention = private or conn.is_mention(text)
        is_action = text.startswith("\x01ACTION ")
        if is_action:
            text = text[len("\x01ACTION ") :].rstrip("\x01")
            short = "* " + nick + " " + text
        else:
            short = nick + ": " + text
        line = "Private message from " + short if private else conn.channel_label(target, short)
        if private:
            sound = "private"
        elif mention:
            sound = "mention"
        else:
            sound = "message"
        channel = in_channel(target)
        place = None
        if private and nick and "." not in nick:
            place = conn.open_query(nick)
        elif channel:
            place = target
        conn.add_message(
            line, speak=True, chat=True, mention=mention, sound=sound, skippable=not mention, place=place
        )
        if place:
            conn.note_unread(place, mention, short)  # Control+J says the place first
            conn.log_chat(place, short)
        conn.note_links(text, nick, target if channel else "private message")
        conn.fire_script_event(
            "ACTION" if is_action else "TEXT",
            nick=nick,
            chan=target if channel else "",
            target=target if channel else nick,
            text=text,
        )

    def on_notice(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        nick = message.nick
        target, text = message.params[0], message.params[1]
        if text.startswith("\x01"):
            reply = text.strip("\x01")
            conn.add_message(f"Reply from {nick or 'server'}: {reply}")
            return
        # Notices from people and services (like NickServ) are spoken.
        # Notices from the server itself (the name has a dot in it, like
        # irc.libera.chat) go in the list but stay quiet.
        who = nick if nick else "server"
        is_server = "." in who
        conn.add_message(
            "Notice from " + who + ": " + text,
            speak=not is_server,
            chat=not is_server,
            sound=None if is_server else "message",
            place=target if in_channel(target) else None,
        )
        if not is_server:
            channel = in_channel(target)
            if channel:
                conn.log_chat(target, f"Notice from {who}: {text}")
            conn.note_links(text, nick, target if channel else "private message")
            conn.fire_script_event(
                "NOTICE",
                nick=nick,
                chan=target if channel else "",
                target=target if channel else nick,
                text=text,
            )

    def on_server_error(self, message: Message) -> None:
        """Server error replies, for example "no such nick" or "cannot join"."""
        if len(message.params) >= 2:
            self.conn.add_message("Server message: " + message.params[-1], speak=True)
