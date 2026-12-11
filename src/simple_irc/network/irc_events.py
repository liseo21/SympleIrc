"""What happens when the server says something: messages, joins, parts, kicks,
invites, nickname changes and errors.

Each command the server can send has its own method, looked up in a table."""

from __future__ import annotations

import random
import time
from collections import deque
from collections.abc import Callable
from typing import TYPE_CHECKING

from simple_irc.network import account_registration, link_titles
from simple_irc.network.bouncer import NETWORKS_BATCH, PLAYBACK_BATCHES, is_znc_marker, is_znc_module
from simple_irc.network.channel_rename import rename_channel
from simple_irc.network.channel_settings import LISTS
from simple_irc.network.multiline import CAP as MULTILINE_CAP
from simple_irc.network.sasl_login import SignInStage
from simple_irc.network.server_notes import KINDS as NOTE_KINDS
from simple_irc.network.server_notes import describe as describe_note
from simple_irc.network.whois_info import WhoisInfo, how_long
from simple_irc.protocol.irc_protocol import JOIN_FAILURES, irc_lower, is_ctcp_request, remember
from simple_irc.protocol.links import find_links
from simple_irc.protocol.message import Message
from simple_irc.settings import say_as
from simple_irc.settings.settings_store import nick_list, person_sound, place_note

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection


# What an ignored person sends that is hidden: messages, actions, notices,
# CTCP requests (which are not answered either), and invites. Joining, leaving
# and nickname changes are still shown, so you know who is in the channel.
IGNORABLE = frozenset({"PRIVMSG", "NOTICE", "INVITE", "TAGMSG", "REDACT"})
HISTORY_BATCHES = ("chathistory", "draft/chathistory")
TYPING_TAGS = ("+typing", "+draft/typing")
WAKE = 600  # seconds of quiet in a channel before "#python wakes up" (release 5.6)
BOT_TAGS = ("bot", "draft/bot")  # the server marks a bot's messages (release 3.19)
CONTEXT_TAGS = ("+draft/channel-context", "+channel-context")  # release 3.20
NICKS_KEPT = 20  # nicknames kept for each person, for /nicks (release 3.71)
MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip


def long_ago(seconds: float) -> str:
    """ "12 years", "5 months", "20 days", or less as how_long says it."""
    days = int(seconds // 86400)
    if days >= 730:
        return f"{days // 365} years"
    if days >= 60:
        return f"{days // 30} months"
    return how_long(max(1, int(seconds)))


def created_text(channel: str, stamp: float, now: float | None = None) -> str:
    """ "#python was made 12 years ago, on 3 March 2014." (release 3.93)"""
    made = time.localtime(stamp)
    ago = long_ago((time.time() if now is None else now) - stamp)
    return f"{channel} was made {ago} ago, on {made.tm_mday} {MONTH_NAMES[made.tm_mon - 1]} {made.tm_year}."


SAID_KEPT = 200  # messages kept for each place, for /from (release 3.64)
TYPING_FRESH = 6  # seconds a "typing" notice lasts, unless renewed (the IRCv3 rule)
MAX_WHOIS = 50  # /whois replies gathered at once, until each ends
MAX_TOPICS = 50  # topics kept for each channel, for /topics (release 4.27)


def in_channel(target: str) -> bool:
    return target[:1] in ("#", "&")


# The lines that make up a /whois reply, gathered and read as one message at 318.
WHOIS_PARTS = ("311", "312", "313", "317", "319", "330", "671")


class EventHandler:
    """Reacting to each line from one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.whois: dict[str, list[str]] = {}  # the parts of a /whois reply, until it ends
        self.whois_info: dict[str, WhoisInfo] = {}  # the same, for the who-is window (release 2.4)
        self.away_said: dict[str, str] = {}  # the last away message heard from each person
        # IRCv3 batches, by their id: (kind, the channel or person it is about, lines so far).
        self.batches: dict[str, tuple[str, str, int]] = {}
        self.typing: dict[str, float] = {}  # person (irc_lower) -> when they were said to be typing
        # channel (irc_lower) -> person (irc_lower) -> (when, nick), for /typing (release 3.60)
        self.channel_typing: dict[str, dict[str, tuple[float, str]]] = {}
        self.table: dict[str, Callable[[Message], None]] = {
            "PING": self.on_ping,
            "PONG": self.on_pong,  # release 3.57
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
            "333": self.on_topic_who,
            "331": self.on_no_topic,
            "TOPIC": self.on_topic_change,
            "005": self.on_server_features,
            "353": self.on_names,
            "366": self.on_names_end,
            "MODE": self.on_mode,
            "BOUNCER": self.on_bouncer,
            "324": self.on_channel_modes,
            "329": self.on_created,
            "482": self.on_not_operator,
            "404": self.on_cannot_send,  # release 4.59
            "472": self.on_unknown_mode,
            "341": self.on_inviting,
            "301": self.on_away_reply,
            "305": self.on_back,
            "306": self.on_away,
            "318": self.on_whois_end,
            # IRCv3 (capabilities.py)
            "BATCH": self.on_batch,
            "AWAY": self.on_away_notify,
            "CHGHOST": self.on_chghost,
            "TAGMSG": self.on_tagmsg,
            "MARKREAD": self.on_markread,
            "REDACT": lambda message: self.conn.message_actions.on_redact(message),  # release 3.6
            "RENAME": self.on_rename,  # release 3.13
            "REGISTER": self.on_registration,  # release 3.15 (account_registration.py)
            "VERIFY": self.on_registration,
            "SETNAME": self.on_setname,  # release 3.16
            "ACCOUNT": self.on_account,  # release 3.17
            "METADATA": self.on_metadata,  # release 3.18 (profiles.py)
            "761": self.on_key_value,
            "766": self.on_key_value,
            "352": self.on_who_reply,
            # The channel list (channel_list.py)
            "321": lambda message: self.conn.channel_list.on_start(),
            "322": lambda message: self.conn.channel_list.on_item(list(message.params)),
            "323": lambda message: self.conn.channel_list.on_end(),
            "263": self.on_list_refused,  # try again later
            "416": self.on_list_refused,  # too many matches
            # The friends list (notify.py)
            "376": lambda message: self.conn.notify.start(),  # the end of the welcome message
            "422": lambda message: self.conn.notify.start(),  # no welcome message
            "730": lambda message: self.conn.notify.on_online(message.params[-1] if message.params else ""),
            "731": lambda message: self.conn.notify.on_offline(message.params[-1] if message.params else ""),
            "303": lambda message: self.conn.notify.on_ison(message.params[-1] if message.params else ""),
            "734": lambda message: self.conn.notify.on_full(),
        }
        for letter, (entry, end, _) in LISTS.items():  # bans and the like (release 2.8)
            self.table[entry] = lambda message, letter=letter: self.list_entry(letter, message)
            self.table[end] = lambda message, letter=letter: self.list_end(letter, message)
        for number in WHOIS_PARTS:
            self.table[number] = self.on_whois_part
        for number in ("903", "904", "905", "906", "907"):
            self.table[number] = self.on_login_result
        for number in JOIN_FAILURES:
            self.table[number] = self.on_join_failure
        for kind in NOTE_KINDS:  # FAIL, WARN and NOTE (releases 3.6 and 3.12)
            self.table[kind] = self.on_standard_reply

    def handle(self, message: Message) -> None:
        nick = message.nick
        # A name with a dot in it is a server (nicknames cannot have dots), and is never ignored.
        if message.command in IGNORABLE and nick and "." not in nick and self.conn.is_ignored(nick):
            return  # someone on your ignore list: not shown, not spoken, no script, no reply
        if self.conn.multiline.collect(message):
            return  # part of a message of several lines, handled whole when it ends (release 3.4)
        batch = self.batches.get(message.tags.get("batch", ""))
        if batch is not None and batch[0] in self.replay_kinds():
            # History the server is replaying: shown, but not spoken or answered.
            self.conn.replaying = batch[1]
            if message.command in ("PRIVMSG", "NOTICE"):
                self.batches[message.tags["batch"]] = (batch[0], batch[1], batch[2] + 1)
        if message.command in ("PRIVMSG", "NOTICE") and not is_znc_marker(message.prefix):
            self.conn.bouncer.counted()  # older ZNC's playback (release 2.9)
        if nick and any(tag in message.tags for tag in BOT_TAGS):
            self.conn.members.set_bot(nick)  # release 3.19
        handler = self.table.get(message.command)
        if handler is not None:
            handler(message)
        elif message.is_error_reply:
            self.on_server_error(message)

    # ---- small helpers ------------------------------------------------------

    def replay_kinds(self) -> tuple[str, ...]:
        """The batches of old messages, shown but not spoken: history, and a bouncer's
        playback if you ticked Bouncers in settings (release 2.9)."""
        return HISTORY_BATCHES + (PLAYBACK_BATCHES if self.conn.frame.settings.bouncers else ())

    def is_me(self, nick: str) -> bool:
        return nick.lower() == self.conn.nick.lower()

    def who(self, nick: str) -> str:
        """nick, with "(bot)" after it for a bot, if you chose that (release 3.19)."""
        if self.conn.frame.settings.mark_bots and nick and self.conn.members.is_bot(nick):
            return nick + " (bot)"
        return nick

    def context(self, message: Message) -> str:
        """ ", about #channel" for a private message the sender's program says is about a
        channel, if you chose to hear that (release 3.20)."""
        if not self.conn.frame.settings.channel_context:
            return ""
        channel = next((message.tags[tag] for tag in CONTEXT_TAGS if message.tags.get(tag)), "")
        return f", about {channel}" if in_channel(channel) else ""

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

    def on_pong(self, message: Message) -> None:
        """The server's answer to a PING. If it answers /lag (release 3.57), say how long it took."""
        conn = self.conn
        token = message.params[-1] if message.params else ""
        if conn.lag_asked is None or conn.lag_asked[0] != token:
            return
        took = round((time.monotonic() - conn.lag_asked[1]) * 1000)
        conn.lag_asked = None
        since = (
            f" Connected for {how_long(int(time.time() - conn.connected_at))}." if conn.connected_at else ""
        )
        ms = "1 millisecond" if took == 1 else f"{took} milliseconds"
        conn.add_message(f"The server answered in {ms}.{since}", speak=True)

    def on_welcome(self, message: Message) -> None:
        conn = self.conn
        conn.connected_at = time.time()  # for /lag (release 3.57)
        conn.registered = True
        conn.connected = True
        conn.sign_in.stage = SignInStage.DONE
        conn.caps.welcomed()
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
        conn.bouncer.welcomed()  # soju's networks (release 2.9)
        conn.profiles.subscribe()  # people's profiles, if switched on (release 3.18)
        conn.run_connect_commands()  # your lines for after connecting, before joining
        conn.regain_nick()
        for channel in conn.rejoin:
            conn.send_raw(conn.join_line(channel))
        conn.fire_script_event("CONNECT")

    def on_nick_taken(self, message: Message) -> None:
        conn = self.conn
        if conn.registered:
            # You asked for a new nickname with /nick and someone has it.
            # You keep the one you have.
            wanted = message.param(1) or "That nickname"
            conn.add_message(f"{wanted} is taken. You are still {conn.nick}.", speak=True)
            return
        # Still connecting: your second-choice nicknames first, one after another.
        alternatives = nick_list(conn.profile.alt_nicks)
        if conn.alt_tries < len(alternatives):
            conn.nick = alternatives[conn.alt_tries]
            conn.alt_tries += 1
            conn.add_message("That nickname is taken. Trying " + conn.nick + ".")
            conn.send_raw("NICK " + conn.nick)
            return
        # Then the same name with _ on the end.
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
            self.conn.caps.on_cap(message.params)

    def on_authenticate(self, message: Message) -> None:
        if message.params:
            self.conn.sign_in.on_authenticate(message.params[0])

    def on_login_result(self, message: Message) -> None:
        self.conn.sign_in.on_result(message.command, message.params)

    def on_unknown_command(self, message: Message) -> None:
        if len(message.params) >= 2 and message.params[1].upper() == "CAP":
            self.conn.caps.unknown()
        else:
            self.on_server_error(message)

    # ---- channels -------------------------------------------------------------

    def on_join(self, message: Message) -> None:
        conn = self.conn
        who = message.nick
        where = message.param(0)
        conn.members.joined(where, who)
        if self.is_me(who):
            conn.own_host = message.prefix.rpartition("@")[2] if "@" in message.prefix else conn.own_host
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
            conn.just_joined.add(irc_lower(where))  # its people are counted at the end of NAMES
            note = place_note(conn.frame.settings.place_notes, conn.profile.id, where)
            if note:
                conn.add_message(f"Your note for {where}: {note}", speak=True, where=where)  # release 3.45
            key = conn.offer_keys.pop(irc_lower(where), "")
            if key and conn.saved_keys().get(irc_lower(where)) != key:
                conn.frame.offer_channel_key(conn, where, key)  # asks whether to save it
            if conn.frame.settings.chat_history:
                conn.ask_history(where)
        else:
            conn.saw(who, f"joined {where}")  # /seen (release 3.46)
            conn.came_or_went(where, who, "joined")  # /joined (release 3.68)
            if not conn.replaying:
                conn.tells.seen(who)  # /tell (release 3.28)
            hidden = conn.noise.split_join(who, where) or conn.noise.hides(where, who)
            conn.add_message(
                who + " joined " + where + ".",
                speak=True,
                sound="join",
                skippable=True,
                place=where,
                hidden=hidden,
            )
            if conn.frame.settings.note_on_join and not conn.replaying and not hidden:
                self.say_person_note(who)  # after the join, said once (release 4.98)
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
            conn.saw(nick, f"left {where}")  # /seen (release 3.46)
            conn.came_or_went(where, nick, "left")  # /joined (release 3.68)
            conn.add_message(
                nick + " left " + where + ".",
                speak=True,
                sound="leave",
                skippable=True,
                place=where,
                hidden=conn.noise.hides(where, nick),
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
                sound="kicked",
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
        if not self.is_me(message.params[0]):
            # invite-notify (release 3.17): someone invited another person to a channel you are in.
            if self.conn.frame.settings.invite_notices:
                self.conn.add_message(
                    f"{nick} invited {message.params[0]} to {channel}.",
                    speak=True,
                    skippable=True,
                    place=channel,
                )
            return
        self.conn.add_message(
            nick + " invited you to " + channel + ". Type /join " + channel + " to go in.",
            speak=True,
            mention=True,
            sound="invite",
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
        self.conn.channel_settings.topic(channel, topic)
        self.conn.add_message("Topic for " + channel + ": " + topic, speak=True, where=channel)
        self.conn.note_links(topic, "the topic", channel)

    def on_topic_who(self, message: Message) -> None:
        """333: who set the topic, and when. Kept quietly, for /topicwho (release 3.81)."""
        if len(message.params) < 3:
            return
        channel, setter = message.params[1], message.params[2].split("!")[0]
        stamp = message.param(3)
        self.conn.topic_set[irc_lower(channel)] = (setter, float(stamp) if stamp.isdigit() else 0.0)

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
        before = conn.channel_settings.topics.get(irc_lower(channel), "")
        if before != topic and not conn.replaying:  # for /oldtopic (release 3.55)
            conn.topic_changes[irc_lower(channel)] = (time.time(), message.nick, before)
            kept = conn.topic_history.setdefault(irc_lower(channel), [])  # /topics (release 4.27)
            if not kept and before:
                kept.append((0.0, "", before))  # the topic when you joined
            kept.append((time.time(), message.nick, topic))
            del kept[:-MAX_TOPICS]
        conn.channel_settings.topic(channel, topic)
        if not conn.replaying:
            conn.topic_set[irc_lower(channel)] = (message.nick, time.time())  # /topicwho
        who = "You" if self.is_me(message.nick) else message.nick
        if topic:
            conn.add_message(f"{who} changed the topic of {channel} to: {topic}", speak=True, place=channel)
            conn.log_chat(channel, f"{message.nick} changed the topic to: {topic}")
            conn.note_links(topic, message.nick, channel)
        else:
            conn.add_message(f"{who} cleared the topic of {channel}.", speak=True, place=channel)

    def on_server_features(self, message: Message) -> None:
        """005: what this server supports. The marks for ranks, and how much history it gives."""
        for token in message.params[1:-1]:
            if token.startswith("PREFIX="):
                self.conn.members.set_prefixes(token[len("PREFIX=") :])
            elif token.upper().startswith("CHANMODES="):
                self.conn.channel_settings.server_features(token)
                self.conn.members.set_chanmodes(token)
            elif token.upper().startswith("CHATHISTORY=") and token.partition("=")[2].isdigit():
                self.conn.history_limit = int(token.partition("=")[2])
            elif token.upper() == "MONITOR" or token.upper().startswith("MONITOR="):
                self.conn.notify.server_features(token)
            elif token.upper().startswith("BOT="):
                self.conn.members.bot_flag = token.partition("=")[2][:1]  # release 3.19

    def on_names(self, message: Message) -> None:
        """353: some of the people in a channel. Kept for the names list, not shown."""
        if len(message.params) >= 3:
            self.conn.members.add_names(message.params[-2], message.params[-1])

    def on_names_end(self, message: Message) -> None:
        if len(message.params) >= 2:
            self.conn.members.end_names(message.params[1])
            self.count_people(message.params[1])
            bots = self.conn.frame.settings.mark_bots and self.conn.members.bot_flag
            if (self.conn.caps.has("away-notify") or bots) and in_channel(message.params[1]):
                # Who is away already; away-notify tells of changes from now on. And who
                # is a bot, if you chose to hear that (release 3.19).
                self.conn.send_raw("WHO " + message.params[1])

    def count_people(self, channel: str) -> None:
        """Say how many people are in a channel you just joined, if you chose that (release 3.38)."""
        conn = self.conn
        key = irc_lower(channel)
        if key not in conn.just_joined:
            return
        conn.just_joined.discard(key)
        if conn.frame.settings.join_count and in_channel(channel):
            count = len(conn.members.names(channel))
            people = "1 person" if count == 1 else f"{count} people"
            conn.add_message(f"{people} in {channel}.", speak=True, where=channel)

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
        """324: the reply to /mode on its own, or for the channel settings window."""
        if len(message.params) >= 2 and self.conn.channel_settings.modes(
            message.params[1], list(message.params[2:])
        ):
            return
        if len(message.params) >= 2 and irc_lower(message.params[1]) in self.conn.created_wanted:
            # Asked by /created, for the 329 that follows (release 3.93). Only this once, so a
            # server that never sends 329 does not hide your own /mode later.
            self.conn.created_wanted.discard(irc_lower(message.params[1]))
            self.conn.created_asked.add(irc_lower(message.params[1]))
            return
        if len(message.params) >= 3:
            modes = " ".join(message.params[2:])
            self.conn.add_message(f"Modes for {message.params[1]}: {modes}", speak=True)

    def on_created(self, message: Message) -> None:
        """329: when a channel was made. Said if /created asked (release 3.93)."""
        if len(message.params) < 3 or not message.params[2].isdigit():
            return
        conn = self.conn
        key = irc_lower(message.params[1])
        conn.channel_created[key] = float(message.params[2])
        if key in conn.created_asked or key in conn.created_wanted:
            conn.created_asked.discard(key)
            conn.created_wanted.discard(key)
            conn.add_message(created_text(message.params[1], float(message.params[2])), speak=True)

    def list_entry(self, letter: str, message: Message) -> None:
        """367, 348 or 346: one ban, exception or invite entry."""
        if len(message.params) < 3:
            return
        channel, mask = message.params[1], message.params[2]
        if not self.conn.channel_settings.entry(letter, channel, mask):
            self.conn.add_message(f"{channel} {LISTS[letter][2]}: {mask}")

    def list_end(self, letter: str, message: Message) -> None:
        """368, 349 or 347: the end of a list."""
        if len(message.params) >= 2 and not self.conn.channel_settings.list_end(letter, message.params[1]):
            self.conn.add_message(f"End of the {LISTS[letter][2]} of {message.params[1]}.")

    def on_not_operator(self, message: Message) -> None:
        """482: you need to be an operator. While the settings window waits, a list it will not get."""
        if not self.conn.channel_settings.refused(message.param(1)):
            self.on_server_error(message)

    def on_cannot_send(self, message: Message) -> None:
        """404: a channel did not take your message. With "Put a message a channel refused
        back in the typing box" on, it goes back there (release 4.59)."""
        conn = self.conn
        channel = message.param(1)
        text = conn.refusable.pop(irc_lower(channel), None)
        if not conn.frame.settings.refused_back or not text:
            self.on_server_error(message)
            return
        conn.frame.give_back(conn, channel, text, message.params[-1])

    def on_unknown_mode(self, message: Message) -> None:
        """472: the server has no such mode."""
        if not self.conn.channel_settings.refused(None):
            self.on_server_error(message)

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
            self.whois_info.setdefault(irc_lower(nick), WhoisInfo(nick)).away = text
            return
        # Servers say this after every message you send them, so it is spoken
        # only when it is new.
        new = self.away_said.get(irc_lower(nick)) != text
        remember(self.away_said, irc_lower(nick), text)
        self.conn.add_message(f"{nick} is away: {text}", speak=new)

    def on_back(self, message: Message) -> None:
        self.conn.marked_away = False
        self.conn.away_answered.clear()
        self.conn.frame.away_changed(self.conn, False)  # what you missed (release 2.5)
        if self.conn.auto_back:  # auto-away: shown, not said
            self.conn.auto_back = False
            self.conn.add_message("Marked back, as you are using the computer again.")
            return
        self.conn.add_message("You are no longer marked as away.", speak=True)

    def on_away(self, message: Message) -> None:
        self.conn.marked_away = True
        self.conn.frame.away_changed(self.conn, True)
        if self.conn.auto_away:  # auto-away: shown, not said
            minutes = self.conn.frame.settings.away_minutes
            self.conn.add_message(f"Marked away, as you have not used the computer for {minutes} minutes.")
            return
        self.conn.add_message("You are marked as away. Type /away on its own when you are back.", speak=True)

    def on_whois_part(self, message: Message) -> None:
        """One line of a /whois reply: gathered, then read as one message at the end."""
        params = message.params
        if len(params) < 3:
            return
        nick = params[1]
        if irc_lower(nick) not in self.whois:
            remember(self.whois, irc_lower(nick), [], MAX_WHOIS)
        if irc_lower(nick) not in self.whois_info:
            remember(self.whois_info, irc_lower(nick), WhoisInfo(nick), MAX_WHOIS)
        parts = self.whois[irc_lower(nick)]
        info = self.whois_info[irc_lower(nick)]
        command = message.command
        if command == "311" and len(params) >= 6:
            parts.insert(0, f"{params[2]}@{params[3]}, real name {params[5]}")
            info.nick, info.address, info.real_name = nick, f"{params[2]}@{params[3]}", params[5]
        elif command == "312":
            parts.append("on server " + params[2])
            info.server = params[2]
        elif command == "313":
            parts.append("a server operator")
            info.operator = True
        elif command == "317" and params[2].isdigit():
            parts.append("idle " + how_long(int(params[2])))
            info.idle = int(params[2])
        elif command == "319":
            channels = [c.lstrip(self.conn.members.marks) for c in params[-1].split()]
            parts.append("in " + ", ".join(channels))
            info.channels += [c for c in channels if c not in info.channels]
        elif command == "330":
            parts.append("signed in as " + params[2])
            info.account = params[2]
        elif command == "671":
            parts.append("using a secure connection")
            info.secure = True

    def on_whois_end(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        nick = message.params[1]
        parts = self.whois.pop(irc_lower(nick), [])
        info = self.whois_info.pop(irc_lower(nick), None)
        conn = self.conn
        in_window = irc_lower(nick) in conn.whois_window or conn.frame.settings.whois_window
        conn.whois_window.discard(irc_lower(nick))
        if info is not None and info.address and in_window:
            conn.frame.show_whois(conn, info)  # the who-is window (release 2.4)
        elif parts:
            conn.add_message(f"{nick}: " + ". ".join(parts) + ".", speak=True)

    # ---- people ---------------------------------------------------------------

    def on_nick(self, message: Message) -> None:
        if not message.params:
            return
        conn = self.conn
        nick, new_nick = message.nick, message.params[0]
        conn.members.renamed(nick, new_nick)
        conn.rename_place(nick, new_nick)
        conn.profiles.renamed(nick, new_nick)
        if self.is_me(nick):
            conn.nick = new_nick
            conn.add_message("You are now known as " + new_nick + ".", speak=True)
        else:
            hidden = conn.noise.hides_everywhere(self.shared_channels(new_nick), nick)
            conn.add_message(
                nick + " is now known as " + new_nick + ".", speak=True, skippable=True, hidden=hidden
            )
        conn.noise.renamed(nick, new_nick)
        if not self.is_me(nick):
            conn.saw(nick, f"changed nickname to {new_nick}")  # /seen (release 3.46)
            conn.saw(new_nick, f"changed nickname from {nick}")
            if not conn.replaying:  # /nicks (release 3.71)
                trail = conn.nick_trail.get(irc_lower(nick)) or [nick]
                if irc_lower(trail[-1]) != irc_lower(new_nick):
                    trail.append(new_nick)
                del trail[:-NICKS_KEPT]
                conn.nick_trail[irc_lower(nick)] = conn.nick_trail[irc_lower(new_nick)] = trail
            conn.tells.seen(new_nick)  # /tell (release 3.28)
            if conn.last_private and irc_lower(conn.last_private[1]) == irc_lower(nick):
                conn.last_private = (conn.last_private[0], new_nick)  # /answer follows them
            if irc_lower(nick) in conn.waiting_for:  # /waitfor follows them too (release 3.92)
                conn.waiting_for.discard(irc_lower(nick))
                conn.waiting_for.add(irc_lower(new_nick))
        conn.fire_script_event("NICK", nick=nick, newnick=new_nick, text="")

    def on_away_notify(self, message: Message) -> None:
        """AWAY from someone (away-notify): they went away, or came back. Kept for the
        people list, not shown."""
        if message.nick:
            self.conn.members.set_away(message.nick, bool(message.param(0)))

    def on_who_reply(self, message: Message) -> None:
        """352: one person in a WHO reply. G in their flags means they are away, and the
        server's bot letter (BOT=B) that they are a bot."""
        if len(message.params) >= 7:
            members = self.conn.members
            members.set_away(message.params[5], "G" in message.params[6])
            if members.bot_flag and members.bot_flag in message.params[6]:
                members.set_bot(message.params[5])

    def on_chghost(self, message: Message) -> None:
        """Someone's address changed (chghost). Nothing to show: without this, the
        server would have made it look like they left and came back."""

    def on_quit(self, message: Message) -> None:
        nick = message.nick
        conn = self.conn
        were_in = conn.members.quit(nick)
        conn.saw(nick, "quit")  # /seen (release 3.46)
        for channel in were_in:
            conn.came_or_went(channel, nick, "quit")  # /joined (release 3.68)
        hidden = conn.noise.split_quit(nick, message.param(0), were_in) or conn.noise.hides_everywhere(
            were_in, nick
        )
        conn.add_message(nick + " quit.", speak=True, sound="leave", skippable=True, hidden=hidden)
        self.conn.fire_script_event("QUIT", nick=nick, text=message.param(0))

    # ---- messages ---------------------------------------------------------------

    def wake_up(self, channel: str, quietly: bool) -> None:
        """A message in channel: after WAKE seconds or more of quiet there, say "#python
        wakes up" first, if you chose that (release 5.6). Your own messages, and hidden
        ones, count as the channel talking but say nothing."""
        conn = self.conn
        now = time.monotonic()
        before = conn.heard_at.get(irc_lower(channel))
        conn.heard_at[irc_lower(channel)] = now
        if quietly or before is None or now - before < WAKE or not conn.frame.settings.channel_wakes:
            return
        conn.add_message(f"{channel} wakes up.", speak=True, skippable=True, place=channel)

    def say_person_note(self, nick: str) -> None:
        """Your /personnote for someone, said the first time they talk after the program
        starts (release 4.93)."""
        conn = self.conn
        note = place_note(conn.frame.settings.person_notes, conn.profile.id, nick)
        if note and irc_lower(nick) not in conn.noted_people:
            conn.noted_people.add(irc_lower(nick))
            conn.add_message(f"Your note for {nick}: {note}", speak=True)

    def on_privmsg(self, message: Message) -> None:
        if len(message.params) < 2:
            return
        conn = self.conn
        nick = message.nick
        target, text = message.params[0], message.params[1]
        if self.from_bouncer(message, text):
            return
        if self.is_me(nick) and (conn.echoing() or conn.replaying):
            if not is_ctcp_request(text) or text.startswith("\x01ACTION "):
                conn.show_echo("PRIVMSG", target, text, message)
            return  # your own message, back from the server
        if is_ctcp_request(text):
            # CTCP requests are answered quietly. They are not chat. Old ones in history are not.
            if not conn.replaying:
                conn.ctcp.on_request(nick, text)
            return
        self.typing.pop(irc_lower(nick), None)  # they finished typing
        self.channel_typing.get(irc_lower(target), {}).pop(irc_lower(nick), None)
        if not conn.replaying and not self.is_me(nick):
            conn.tells.seen(nick)  # /tell (release 3.28)
        private = self.is_me(target)
        if not private and not conn.replaying:
            conn.noise.talked(target, nick)  # for /channelnoise recent
        # A reply to your message counts too, if you chose that (release 3.8).
        mention = private or conn.is_mention(text, "" if private else target)
        mention = mention or conn.message_actions.counts_as_mention(message)
        hushed = not private and not mention and conn.is_hushed(nick)  # shown, not spoken (release 3.37)
        # Hidden for its words, if you chose them with /hidewords (release 3.44).
        hidden = not private and not mention and say_as.has_any(conn.frame.settings.hidden_words, text)
        is_action = text.startswith("\x01ACTION ")
        note = conn.message_actions.reply_note(message)  # release 3.5
        if private:
            note = self.context(message) + note  # release 3.20
        shown = self.who(nick)  # release 3.19
        if is_action:
            text = text[len("\x01ACTION ") :].rstrip("\x01")
            short = "* " + shown + note + " " + text
        else:
            short = shown + note + ": " + text
        line = "Private message from " + short if private else conn.channel_label(target, short)
        # The line without the name, to say when the same person goes on (release 4.26).
        bare = (
            line[: len(line) - len(short)] + text
            if not private and not is_action and line.endswith(short)
            else ""
        )
        if private:
            sound = "private"
        elif mention:
            sound = "mention"
        else:
            sound = "message"
        if conn.message_actions.to_you(message):
            sound = "reply|" + sound  # the reply sound, if you chose one (release 3.9)
        elif not private and not mention:
            sound = person_sound(conn.frame.settings.person_sounds, nick) or sound  # release 3.41
            if is_action:
                sound = "action|" + sound  # the /me sound, if you chose one (release 3.75)
        channel = in_channel(target)
        place = None
        if private and nick and "." not in nick:
            place = conn.open_query(nick)
            if not conn.replaying:
                conn.last_private = (time.time(), nick)  # for /answer (release 3.31)
                conn.last_private_text = f"{nick} {text}" if is_action else text  # /lastprivate
                if conn.marked_away and conn.frame.settings.away_reply:
                    conn.answer_away(nick)  # release 3.34
        elif channel:
            place = target
        ref = conn.message_actions.ref(message, nick, place, text) if place else None
        if place and not conn.replaying and not hidden:
            conn.last_said[irc_lower(nick)] = (time.time(), nick, place, text)  # /last (release 3.43)
            conn.said_lines.setdefault(irc_lower(place), deque(maxlen=SAID_KEPT)).append(
                (nick, text, time.time())
            )  # /from
        if place and not self.is_me(nick):
            conn.saw(nick, f"spoke in {place}" if channel else "sent you a private message")  # /seen
            if channel:
                conn.count_message(place, nick, mention)  # /stats, /active and /catchup
            elif not conn.replaying:
                conn.private_count += 1  # /uptime (release 3.74)
        waited = place and not conn.replaying and not self.is_me(nick) and irc_lower(nick) in conn.waiting_for
        if channel and not conn.replaying:
            self.wake_up(target, hidden or self.is_me(nick))
        conn.add_message(
            line,
            hidden=hidden,
            speak=not hushed,
            chat=True,
            mention=mention,
            sound=None if hushed else sound,
            skippable=not mention,
            place=place,
            ref=ref,
            who=(nick, bare),
        )
        if place and not hidden and not conn.replaying and not self.is_me(nick):
            self.say_person_note(nick)
        if waited:  # release 3.92
            conn.waiting_for.discard(irc_lower(nick))
            where = f"in {place}" if channel else "privately"
            conn.add_message(f"{nick} has spoken, {where}, as you waited for.", speak=True, sound="notify")
        if place:
            conn.note_time(place)
            if not conn.replaying:
                conn.note_unread(place, mention, short)  # Control+J says the place first
            conn.log_chat(place, short)
        conn.note_links(text, nick, target if channel else "private message")
        if conn.replaying:
            return  # scripts are not run again for old messages
        if conn.frame.settings.link_titles and not hushed:
            urls = find_links(text)
            if urls:
                link_titles.say_title(conn, urls[0], place)  # release 3.42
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
        if self.from_bouncer(message, text):
            return
        if self.is_me(nick) and (conn.echoing() or conn.replaying):
            if not text.startswith("\x01"):
                conn.show_echo("NOTICE", target, text, message)
            return  # your own notice, or your answer to a CTCP request, back from the server
        if text.startswith("\x01DCC "):
            conn.dcc.on_notice(nick, text.strip("\x01")[4:])
            return
        if text.startswith("\x01"):
            conn.ctcp.on_reply(nick, text)
            return
        # Notices from people and services (like NickServ) are spoken.
        # Notices from the server itself (the name has a dot in it, like
        # irc.libera.chat) go in the list but stay quiet.
        who = nick if nick else "server"
        is_server = "." in who
        conn.add_message(
            "Notice from " + self.who(who) + ": " + text,
            speak=not is_server,
            chat=not is_server,
            sound=None if is_server else "notice",
            place=target if in_channel(target) else None,
        )
        if not is_server:
            channel = in_channel(target)
            if channel:
                conn.note_time(target)
                conn.log_chat(target, f"Notice from {who}: {text}")
            conn.note_links(text, nick, target if channel else "private message")
            if conn.replaying:
                return
            conn.fire_script_event(
                "NOTICE",
                nick=nick,
                chan=target if channel else "",
                target=target if channel else nick,
                text=text,
            )

    # ---- IRCv3 ---------------------------------------------------------------------

    def from_bouncer(self, message: Message, text: str) -> bool:
        """With Bouncers ticked (release 2.9): ZNC's *status answers as server messages,
        and older ZNC's playback markers. True if the line was one of those."""
        if not self.conn.frame.settings.bouncers:
            return False
        if is_znc_module(message.prefix):
            self.conn.add_message(f"{message.nick}: {text}", speak=True)
            return True
        return is_znc_marker(message.prefix) and self.conn.bouncer.marker(message.params[0], text)

    def on_bouncer(self, message: Message) -> None:
        """BOUNCER NETWORK id attributes: soju's networks (release 2.9)."""
        self.conn.bouncer.on_line(list(message.params))

    def on_batch(self, message: Message) -> None:
        """BATCH +id kind [about]: lines that belong together start. BATCH -id: they end.
        History says how many messages it brought, once it ends."""
        tag = message.param(0)
        if tag.startswith("+") and len(tag) > 1 and message.param(1).lower() == MULTILINE_CAP:
            self.conn.multiline.started(tag[1:], message)
        elif tag.startswith("-") and tag[1:] in self.conn.multiline.arriving:
            whole = self.conn.multiline.ended(tag[1:])
            if whole is not None:
                self.conn.handle_combined(whole)
        elif tag.startswith("+") and len(tag) > 1:
            self.batches[tag[1:]] = (message.param(1).lower(), message.param(2), 0)
            if len(self.batches) > 50:  # a server that never ends its batches
                self.batches.pop(next(iter(self.batches)))
        elif tag.startswith("-"):
            kind, about, count = self.batches.pop(tag[1:], ("", "", 0))
            if kind == NETWORKS_BATCH:
                self.conn.bouncer.listed()
            elif kind in PLAYBACK_BATCHES and kind in self.replay_kinds():
                self.conn.replaying = None
                self.conn.bouncer.played_back(about, count)
            elif kind in HISTORY_BATCHES:
                self.conn.replaying = None
                if count:
                    many = "1 earlier message" if count == 1 else f"{count} earlier messages"
                    self.conn.add_message(f"{many} from the history of {about}.", speak=True, where=about)
                else:
                    self.conn.add_message(f"No earlier messages in {about}.", where=about)

    def typing_heard(self, place: str, nick: str) -> bool:
        """Whether someone starting to type in place may be heard: not in a channel or
        conversation you set to speak nothing or only mentions (/speak, /snooze), and not
        someone you hushed in a channel (release 5.1)."""
        conn = self.conn
        if conn.speech_mode(place) != "all":
            return False
        return not (place[:1] in ("#", "&") and conn.is_hushed(nick))

    def on_tagmsg(self, message: Message) -> None:
        """A message with only tags. Used for someone typing to you privately, which
        is said if you switched that on, and for reactions (release 3.7)."""
        conn = self.conn
        if conn.message_actions.on_reaction(message):
            return
        state = next((message.tags[t] for t in TYPING_TAGS if t in message.tags), "")
        nick = message.nick
        target = message.param(0)
        if state and not conn.replaying and target[:1] in ("#", "&") and nick and not self.is_me(nick):
            people = self.channel_typing.setdefault(irc_lower(target), {})  # /typing (release 3.60)
            if state == "active":
                before = people.get(irc_lower(nick), (-TYPING_FRESH, nick))[0]
                people[irc_lower(nick)] = (time.monotonic(), nick)
                fresh = time.monotonic() - before < TYPING_FRESH
                here = conn.frame.active is conn and irc_lower(conn.channel or "") == irc_lower(target)
                settings = conn.frame.settings
                if not fresh and settings.typing_click and self.typing_heard(target, nick):
                    if here:
                        conn.frame.typing_click(conn, target, nick)  # release 5.0
                    elif settings.typing_everywhere:  # another channel: its name too (release 5.2)
                        conn.frame.typing_click(conn, target, f"{nick}, {target}")
            else:
                people.pop(irc_lower(nick), None)
            return
        if not state or conn.replaying or not self.is_me(target) or self.is_me(nick):
            return
        key = irc_lower(nick)
        if state != "active":
            self.typing.pop(key, None)
            return
        fresh = time.monotonic() - self.typing.get(key, -TYPING_FRESH) < TYPING_FRESH
        remember(self.typing, key, time.monotonic())
        if not fresh and conn.frame.settings.typing_click:
            if self.typing_heard(nick, nick):
                conn.frame.typing_click(conn, nick, nick)  # a click and the name (release 5.0)
        elif not fresh and conn.frame.settings.hear_typing:
            conn.add_message(f"{nick} is typing to you.", speak=True, skippable=True, place=nick)

    def on_standard_reply(self, message: Message) -> None:
        """FAIL, WARN or NOTE (server_notes.py). A failed delete is always said, and so
        is a failure of something you just asked for: registering, /setname or a profile
        (releases 3.15 to 3.18). The rest only with "Say the server's warnings and notes"
        ticked (release 3.12)."""
        conn = self.conn
        failed = message.param(0).upper() if message.command == "FAIL" else ""
        if failed == "REDACT":
            conn.message_actions.on_fail(message)  # release 3.6
        elif failed in ("REGISTER", "VERIFY"):
            conn.add_message(account_registration.fail_line(failed, message.params), speak=True)
        elif failed == "METADATA" and conn.profiles.on_fail(message.params):
            return  # an answer: nothing set
        elif failed in ("SETNAME", "METADATA") or (conn.frame.settings.server_notes and message.params):
            conn.add_message(describe_note(message.command, message.params), speak=True)

    def on_rename(self, message: Message) -> None:
        """RENAME #old #new :reason: the server renamed a channel you are in (release 3.13,
        channel_rename.py). Only sent when "Follow a channel when the server renames it"
        is ticked, as the program only asks for it then."""
        if len(message.params) < 2 or not in_channel(message.params[1]):
            return
        conn = self.conn
        old, new, reason = message.params[0], message.params[1], message.param(2)
        if irc_lower(old) not in [irc_lower(c) for c in conn.joined]:
            return  # not a channel you are in
        rename_channel(conn, old, new)
        conn.frame.channel_renamed(conn, old, new)  # its window, and your saved choices
        said = f"{old} is now called {new}" + (f", because: {reason}" if reason else "")
        if said[-1:] not in ".!?":
            said += "."
        conn.add_message(said, speak=True, place=new)

    def shared_channels(self, nick: str) -> list[str]:
        """The channels you are in that nick is in too."""
        return [key for key, here in self.conn.members.channels.items() if irc_lower(nick) in here]

    def about_someone(self, nick: str, text: str) -> None:
        """A line about someone you share a channel with, said like a nickname change."""
        hidden = self.conn.noise.hides_everywhere(self.shared_channels(nick), nick)
        self.conn.add_message(text, speak=True, skippable=True, hidden=hidden)

    def on_registration(self, message: Message) -> None:
        """REGISTER or VERIFY: the server's answer to registering (release 3.15)."""
        found = account_registration.describe(message.command, message.params)
        if found is None:
            return
        text, wants_code = found
        self.conn.verifying = message.param(1) if wants_code else ""
        self.conn.add_message(text, speak=True)

    def on_setname(self, message: Message) -> None:
        """SETNAME :real name: you or someone else changed their real name (release 3.16)."""
        name = message.param(0)
        if self.is_me(message.nick):
            self.conn.add_message(f"Your real name is now: {name}", speak=True)
        elif message.nick:
            self.about_someone(message.nick, f"{message.nick} changed their real name to: {name}")

    def on_account(self, message: Message) -> None:
        """ACCOUNT name, or ACCOUNT *: someone signed in to or out of their account (release
        3.17). Only sent with "Say when people sign in" ticked, as only then is it asked for."""
        nick, account = message.nick, message.param(0)
        if not nick or not account or self.is_me(nick):
            return
        if account == "*":
            text = f"{nick} signed out of their account."
        elif irc_lower(account) == irc_lower(nick):
            text = f"{nick} signed in to their account."
        else:
            text = f"{nick} signed in, as the account {account}."
        self.about_someone(nick, text)

    def on_metadata(self, message: Message) -> None:
        """METADATA target key visibility [value]: a profile changed (release 3.18)."""
        if len(message.params) < 3:
            return
        value = message.params[3] if len(message.params) > 3 else ""
        batched = bool(message.tags.get("batch"))
        self.conn.profiles.on_change(message.params[0], message.params[1], value, batched)

    def on_key_value(self, message: Message) -> None:
        """761 you target key visibility :value, or 766 you target key :text (release 3.18)."""
        if len(message.params) < 3:
            return
        value = message.params[4] if message.command == "761" and len(message.params) > 4 else ""
        self.conn.profiles.on_value(message.params[1], message.params[2], value)

    def on_markread(self, message: Message) -> None:
        """MARKREAD place timestamp=...: where you have read up to, perhaps on another device."""
        stamp = message.param(1)
        if stamp.startswith("timestamp=") and len(stamp) > len("timestamp="):
            self.conn.read_elsewhere(message.param(0), stamp[len("timestamp=") :])

    def on_list_refused(self, message: Message) -> None:
        """The server would not send its channel list, or not now."""
        self.conn.channel_list.stopped()
        why = message.params[-1] if message.params else "no reason given"
        self.conn.add_message(f"The server would not send its channel list now: {why}", speak=True)

    def on_server_error(self, message: Message) -> None:
        """Server error replies, for example "no such nick" or "cannot join"."""
        if len(message.params) >= 2:
            self.conn.add_message("Server message: " + message.params[-1], speak=True)
