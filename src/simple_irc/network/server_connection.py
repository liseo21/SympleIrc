"""One connection to one IRC server.

Everything that belongs to a single server lives here: your nickname on it,
the channels you are in, and the channel you are typing to. The connection
itself runs on the network thread (event_loop.py), where every server has its
own task, so a problem with one server never affects another.

This file connects, notices a dead connection, reconnects automatically and
sends lines. The rest is done by helpers that each look after one job:
  irc_events.py           what to do with each line the server sends
  capabilities.py         asking the server what it can do (IRCv3)
  sasl_login.py           signing in while connecting
  send_pacer.py           the flood guard, which paces the lines sent
  ctcp.py                 answering CTCP requests
  dcc.py                  file transfers and direct chats
  connection_commands.py  the slash commands for one server

Which thread runs what: start, stop, request_reconnect, wake_up and send_raw
may be called from the window. The rest runs on the network thread."""

from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import logging
import ssl
import time
from collections import Counter, deque
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Protocol

from simple_irc.network import client_certificate, known_certificates, proxy
from simple_irc.network.bouncer import Bouncer
from simple_irc.network.capabilities import CHATHISTORY, READ_MARKER, Capabilities
from simple_irc.network.channel_list import ChannelList
from simple_irc.network.channel_members import ChannelMembers
from simple_irc.network.channel_noise import ChannelNoise
from simple_irc.network.channel_settings import ChannelSettings
from simple_irc.network.connection_commands import CONNECT_ALLOWED, ConnectionCommands
from simple_irc.network.ctcp import CtcpResponder
from simple_irc.network.dcc import Dcc
from simple_irc.network.event_loop import network
from simple_irc.network.irc_events import EventHandler
from simple_irc.network.message_actions import MessageActions
from simple_irc.network.multiline import Multiline, split_keeping_spaces
from simple_irc.network.notify import Notify
from simple_irc.network.profiles import Profiles
from simple_irc.network.sasl_login import SignIn
from simple_irc.network.send_pacer import BURST, GAP, MAX_WAITING, TELL_AT, SendPacer, is_urgent
from simple_irc.network.tells import Tells
from simple_irc.protocol.irc_protocol import (
    decode_line,
    irc_lower,
    mentions,
    parse_channel_keys,
    parse_channels,
    read_codes,
    remember,
    sendable,
    split_text,
    strip_codes,
    user_line,
)
from simple_irc.protocol.links import find_links
from simple_irc.protocol.message import Message
from simple_irc.settings import chat_logs
from simple_irc.settings.settings_store import command_lines, place_voice, place_words

if TYPE_CHECKING:
    from simple_irc.network.channel_settings import ChannelState
    from simple_irc.network.message_refs import MessageRef
    from simple_irc.network.whois_info import WhoisInfo
    from simple_irc.settings.settings_store import ServerProfile, Settings

logger = logging.getLogger(__name__)

# How the client notices a dead connection. When Wi-Fi drops, the connection does
# not close, it just goes silent, so the client has to check for itself.
POLL_SECONDS = 10  # wake up this often to check on the connection
PING_AFTER = 45  # after this many quiet seconds, ask the server "are you there?"
DEAD_AFTER = 90  # after this many quiet seconds, give up and reconnect
CONNECT_TIMEOUT = 30  # give up on reaching the server after this many seconds
# After saying goodbye (QUIT), wait this long for the server to hang up before
# closing the connection ourselves. Closing straight away can lose the QUIT: on
# Windows, closing a connection while lines from the server are still waiting
# to be read aborts it, and lines not yet delivered are thrown away.
GOODBYE_WAIT = 2.0
LINE_LIMIT = 64 * 1024  # longest line accepted from a server. Longer lines are skipped.
SEND_LIMIT = 510  # bytes in one line to the server, before the ending CR LF
MAX_QUERIES = 200  # private conversations open at once; a flood of new names closes the oldest
MAX_HOSTS = 2000  # people whose host is remembered, for DCC (release 9.1)
MAX_LAST_SENT = 200  # places your last message is remembered for, in case it is refused (release 4.59)
ADDRESS_ROOM = 80  # room for the !user@host the server puts in front of your nickname
SPOKEN_KEPT = 500  # recent messages kept for each channel, for /active (release 3.52)
SEND_BURST = BURST  # the flood guard: lines that go straight away (see send_pacer.py)
SEND_GAP = GAP  # then one line every this many seconds
UNREAD_KEPT = 5  # missed messages kept for each place, which Control+J reads
HISTORY_COUNT = 50  # messages asked for from a server's history, unless you ask for more
HISTORY_MOST = 100  # the most asked for at once, unless the server allows fewer
MARK_READ_GAP = 30  # seconds between read markers for the place you are in
TYPING_GAP = 3  # seconds between "typing" notices to one person (the IRCv3 rule)


def server_time(value: str | None) -> datetime | None:
    """An IRCv3 time tag, such as 2026-12-05T10:00:00.000Z, as a local time."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)
    except ValueError:
        return None


# The certificate problems "Accept this server's own certificate" lets through
# (release 3.2): made by the server itself, or by someone nobody vouches for.
OWN_CERTIFICATE = (18, 19, 20, 21)


async def open_stream(
    host: str, port: int, certificate: str = "", through: str = "", trust_own: bool = False
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a secure connection to a server, showing it your certificate if you
    have one (for signing in without a password). through is the server's proxy,
    if it has one (proxy.py): the connection is made secure end to end, through it.
    With trust_own, a certificate nobody vouches for is let through on a second
    try, unchecked; ServerConnection.open then compares it with the remembered
    one (known_certificates.py). The tests swap this for a plain one."""
    context = ssl.create_default_context()
    if certificate:
        client_certificate.load_into(context, certificate)
    try:
        return await open_secure(host, port, context, through)
    except ssl.SSLCertVerificationError as error:
        if not trust_own or error.verify_code not in OWN_CERTIFICATE:
            raise
    unchecked = ssl.create_default_context()
    unchecked.check_hostname = False
    unchecked.verify_mode = ssl.CERT_NONE
    if certificate:
        client_certificate.load_into(unchecked, certificate)
    return await open_secure(host, port, unchecked, through)


async def open_secure(
    host: str, port: int, context: ssl.SSLContext, through: str
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    chosen = proxy.parse_proxy(through)
    if chosen is None:
        return await asyncio.open_connection(host, port, ssl=context, server_hostname=host, limit=LINE_LIMIT)
    reader, writer = await proxy.open_through(chosen, host, port, LINE_LIMIT)
    try:
        await writer.start_tls(context, server_hostname=host)
    except BaseException:
        writer.close()
        raise
    return reader, writer


def is_direct(place: str | None) -> bool:
    """Whether place is a direct chat (DCC), which is called =name."""
    return bool(place) and place.startswith("=")  # pyright: ignore[reportOptionalMemberAccess]


def describe(error: BaseException) -> str:
    """An error in words. Some errors, such as a timeout, have no message of their own."""
    if isinstance(error, TimeoutError) and not str(error):
        return "timed out"
    return str(error) or type(error).__name__


# Why a server's security certificate was refused, by OpenSSL's number for it.
CERTIFICATE_PROBLEMS = {
    10: "its security certificate has expired",
    9: "its security certificate is not valid yet. Check that your computer's date and time are right",
    18: "its security certificate is self-signed, so nobody vouches that it is really that server",
    19: "its security certificate is self-signed, so nobody vouches that it is really that server",
    20: "its security certificate is not from an authority your computer trusts",
    21: "its security certificate is not from an authority your computer trusts",
    23: "its security certificate has been withdrawn by whoever issued it",
}
# What an SSL error means when the port is not a secure one at all.
NOT_SECURE_PORT = ("WRONG_VERSION_NUMBER", "RECORD_LAYER_FAILURE", "PACKET_LENGTH_TOO_LONG", "HTTP_REQUEST")


def line_kind(line: str) -> str:
    """The command in a line from the server, such as PRIVMSG or 353, for the log.
    Anything that does not look like a command is just "unrecognised"."""
    words = line.split()
    while words and words[0][:1] in ("@", ":"):  # tags, then who it is from
        words.pop(0)
    kind = words[0] if words else ""
    return kind.upper() if kind.isalnum() and len(kind) <= 20 else "unrecognised"


def explain_connect_error(error: BaseException, server: str, port: int) -> str | None:
    """A failure to connect securely, in plain words, or None if it is some other kind.
    Without this you would hear OpenSSL's own text, such as
    "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"."""
    if isinstance(error, proxy.ProxyError):
        check = "" if "Check" in str(error) else " Check the proxy in this server's settings."
        return f"Could not connect to {server}: {error}{check}"
    if isinstance(error, client_certificate.CertificateFileError):
        return (
            f"Could not connect to {server}: {error}. Check the certificate file in this server's settings."
        )
    if isinstance(error, ssl.SSLCertVerificationError):
        code = error.verify_code
        if code == 62:  # the certificate is for some other name
            why = f"its security certificate is for a different name. Check the address {server} in settings"
        else:
            why = CERTIFICATE_PROBLEMS.get(code) or (
                f"its security certificate could not be checked ({error.verify_message or 'no reason given'})"
            )
        return (
            f"Could not connect to {server} securely: {why}. The connection was refused, "
            "to keep your password and messages safe."
        )
    if isinstance(error, ssl.SSLError) and (error.reason or "") in NOT_SECURE_PORT:
        return (
            f"Port {port} on {server} is not a secure port, so the program would not connect. "
            "Secure IRC is usually on port 6697. Check the port in settings."
        )
    return None


class Window(Protocol):
    """What a connection needs from the main window. The tests use a fake one."""

    @property
    def settings(self) -> Settings: ...

    @property
    def connections(self) -> Sequence[ServerConnection]: ...

    def add_message(
        self,
        text: str,
        speak: bool = False,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
        source: ServerConnection | None = None,
        place: str | None = None,
        when: datetime | None = None,
        hidden: bool = False,
        ref: MessageRef | None = None,
        who: tuple[str, str] | None = None,
    ) -> None: ...

    def replace_message(self, server: str, msgid: str, text: str) -> None:
        """Put text in place of a deleted message, wherever it is shown (release 3.6)."""
        ...

    def add_links(self, urls: list[str], nick: str, where: str, server: str) -> None: ...

    def channel_renamed(self, conn: ServerConnection, old: str, new: str) -> None:
        """The server renamed a channel you are in (release 3.13)."""
        ...

    @property
    def active(self) -> ServerConnection | None: ...

    def fire_script_event(self, event: str, **ctx: str) -> None: ...

    def offer_channel_key(self, conn: ServerConnection, channel: str, key: str) -> None:
        """You joined channel with a password: ask whether to save it (release 2.3)."""
        ...

    def give_back(self, conn: ServerConnection, channel: str, text: str, reason: str) -> None:
        """A channel refused your message: put it back in the typing box (release 4.59)."""
        ...

    def show_whois(self, conn: ServerConnection, info: WhoisInfo) -> None:
        """Open the who-is window for a /whois reply (release 2.4)."""
        ...

    def moved_to(self, conn: ServerConnection, place: str, count: int, mentions: int) -> None:
        """You moved to place, which had count new messages (release 5.9)."""
        ...

    def spoke(self, conn: ServerConnection, place: str) -> None:
        """You said something in place, by /msg or /me (release 5.1)."""
        ...

    def typing_click(self, source: ServerConnection, place: str, nick: str) -> None:
        """Someone started typing: a click and their name (release 5.0)."""
        ...

    def away_changed(self, conn: ServerConnection, away: bool) -> None:
        """The server marked you away, or back (release 2.5)."""
        ...

    def show_channel_settings(self, conn: ServerConnection, state: ChannelState) -> None:
        """Open the channel settings window, now its settings are in (release 2.8)."""
        ...

    def choose_file(self, prompt: str) -> str:
        """Ask which file, for /dcc send. "" if you changed your mind."""
        ...


class ServerConnection:
    """One server. The main window keeps a list of these."""

    def __init__(self, frame: Window, profile: ServerProfile) -> None:
        self.frame = frame  # the main window, used for showing messages
        self.profile = profile  # this server's name, address, nickname and channels
        self.nick = profile.nick
        self.channel: str | None = None  # the channel your typing goes to, on this server
        self.joined: list[str] = []  # every channel you are in, on this server
        self.pending_switch: str | None = None  # a channel to type to once it is joined
        self.titles_proxy_said = False  # said once that link titles are off here (release 9.1)
        self.start_place: str | None = None  # where you left off, joined first time (release 8.5)
        # Connection state, used by the reconnect logic.
        self.connected = False  # True once the server has welcomed you
        self.registered = False
        self.fresh_start = True  # True means "use the saved settings for nick and channels"
        self.restart_requested = False
        self.restart_note = ""
        self.attempts = 0
        self.failures = 0
        self.rejoin: list[str] = []
        self.last_joined: list[str] = []  # where you were when the last good connection ended
        self.last_channel: str | None = None
        self.last_reason = ""
        self.server_said = ""  # the reason in the server's ERROR line, if it sent one
        self.connect_problem = ""  # why the last attempt could not connect securely, in plain words
        self.reached = False  # whether the last attempt got through to the server
        self.nick_tries = 0  # how many other nicknames were tried while connecting
        self.nick_limit: int | None = None  # the server's longest nickname, once known
        self.alt_tries = 0  # how many of your second-choice nicknames were tried (release 2.3)
        # Channel passwords (keys), by channel in small letters: your saved ones, and ones
        # you joined with this time, so reconnecting can join again.
        self.channel_keys: dict[str, str] = {}
        self.refusable: dict[str, str] = {}  # your last message to each place, if it is refused (4.59)
        self.offer_keys: dict[str, str] = {}  # joined with /join #channel key: offer to save it
        # People asked about with /info or Control+I (release 2.4), in small letters:
        # their /whois reply opens the who-is window instead of being said.
        self.whois_window: set[str] = set()
        self.noise = ChannelNoise(self)  # which joins and leaves are shown (release 2.6)
        self.channel_settings = ChannelSettings(self)  # Control+R's window (release 2.8)
        self.bouncer = Bouncer(self)  # ZNC and soju (release 2.9)
        self.own_host = ""  # your address as the server shows it, from your own JOIN (for DCC)
        self.hosts: dict[str, str] = {}  # nick (irc_lower) -> the host their messages come from (9.1)
        self.running = False  # True from start() until stop()
        self.task: concurrent.futures.Future[None] | None = None  # the network task, while running
        # Used only on the network thread:
        self.writer: asyncio.StreamWriter | None = None  # the open connection, if there is one
        self.saying_goodbye = False  # QUIT has been sent on this connection
        self.pacer = SendPacer(SEND_BURST, SEND_GAP)  # the flood guard, and the lines it holds back
        self.drain_handle: asyncio.TimerHandle | None = None  # when the next held-back line goes
        self.connecting: asyncio.Task[tuple[asyncio.StreamReader, asyncio.StreamWriter]] | None = None
        self.wake: asyncio.Event | None = None  # ends the wait between attempts early
        # Private conversations you have open (/query, or someone messaged you).
        # Your typing can go to one of these instead of a channel.
        self.queries: list[str] = []
        # Messages that arrived where you were not looking: where (irc_lower) ->
        # (how many, how many mention you, the name as written).
        self.unread: dict[str, tuple[int, int, str]] = {}
        self.unread_lines: dict[str, list[str]] = {}  # the latest few of them, for Control+J
        self.log_problem_said = False  # a chat log that cannot be written is reported once
        self.members = ChannelMembers()  # who is in each channel
        # IRCv3 (version 42). Used on the network thread, unless it says otherwise.
        self.line_time: datetime | None = None  # when the line being handled was sent (server-time)
        self.line_stamp = ""  # the same, as the server wrote it, for read markers and history
        self.replaying: str | None = None  # the place whose history is being handled, if any
        self.history_limit = 0  # the most history the server gives at once, 0 if it did not say
        self.latest: dict[str, str] = {}  # place (irc_lower) -> the newest message's time tag
        self.read_up_to: dict[str, str] = {}  # place (irc_lower) -> the read marker's time tag
        self.marked_at: dict[str, float] = {}  # place (irc_lower) -> when a marker was last sent
        self.typing_sent: dict[str, float] = {}  # place (irc_lower) -> when "typing" was last sent
        # The helpers.
        self.events = EventHandler(self)
        self.caps = Capabilities(self)
        self.multiline = Multiline(self)  # messages of several lines as one (release 3.4)
        self.message_actions = MessageActions(self)  # replies, deleting, reactions (releases 3.5 to 3.7)
        self.profiles = Profiles(self)  # people's pronouns, status and the like (release 3.18)
        self.verifying = ""  # the account a registration code is wanted for (release 3.15)
        self.sign_in = SignIn(self)
        self.ctcp = CtcpResponder(self)
        self.dcc = Dcc(self)
        self.channel_list = ChannelList(self)  # the server's channels, for /list
        self.notify = Notify(self)  # who on your friends list is online
        self.tells = Tells(self)  # /tell: messages for when someone is next seen (release 3.28)
        self.last_private: tuple[float, str] | None = None  # (when, who) for /answer (release 3.31)
        self.last_private_text = ""  # what it said, for /lastprivate (release 3.97)
        self.away_until = 0.0  # /awayfor: when you are marked back by yourself (release 3.96)
        # Away (auto_away.py): marked by /away, marked by auto-away, and auto-away's
        # coming back not yet answered. The server forgets all of it on reconnecting.
        self.away_by_hand = False
        self.heard_at: dict[str, float] = {}  # channel: when its last message came, for 5.6's wake up
        self.noted_people: set[str] = set()  # whose /personnote was said since the program started (4.93)
        self.away_since = 0.0  # when /away by hand began, by time.monotonic, for "back after" (4.91)
        self.auto_away = False
        self.auto_back = False
        # Release 3.34: whether the server says you are away, what you said, and who
        # has had the away reply since.
        self.marked_away = False
        self.away_reason = ""
        # nick (irc_lower) -> (when, nick as written, place, text), for /last (release 3.43)
        self.last_said: dict[str, tuple[float, str, str, str]] = {}
        # nick (irc_lower) -> (when, nick as written, what they did), for /seen (release 3.46)
        self.seen: dict[str, tuple[float, str, str]] = {}
        # channel (irc_lower) -> messages from each person, and since when, for /stats (release 3.47)
        self.stats: dict[str, Counter[str]] = {}
        self.stats_since: dict[str, float] = {}
        # channel (irc_lower) -> (when, who, the topic before), for /oldtopic (release 3.55)
        self.topic_changes: dict[str, tuple[float, str, str]] = {}
        # channel (irc_lower) -> every topic since you joined, oldest first: (when, who, the
        # topic), when 0 and who "" for the one it had when you joined. /topics (release 4.27)
        self.topic_history: dict[str, list[tuple[float, str, str]]] = {}
        # Who set each channel's topic, and when (seconds since 1970; 0 if not said), for /topicwho.
        self.topic_set: dict[str, tuple[str, float]] = {}
        self.lag_asked: tuple[str, float] | None = None  # /lag (release 3.57): token, when asked
        self.connected_at = 0.0  # when the server welcomed you, for /lag
        self.last_sent: dict[str, str] = {}  # place (irc_lower) -> your last message there, for /fix
        # channel (irc_lower) -> (when, nick) of recent messages, for /active (release 3.52)
        self.spoken: dict[str, deque[tuple[float, str]]] = {}
        self.mentioned: dict[str, deque[float]] = {}  # channel (irc_lower) -> when you were mentioned
        self.snoozed: dict[str, float] = {}
        self.ignored_until: dict[str, tuple[float, str]] = {}  # /ignore bob 1h (release 3.67)
        self.hushed_until: dict[str, tuple[float, str]] = {}  # /hush bob 30m (release 7.8)
        # channel (irc_lower) -> (when, nick, "joined", "left" or "quit"), for /joined (release 3.68)
        self.comings: dict[str, deque[tuple[float, str, str]]] = {}
        # nick (irc_lower) -> the nicknames that person has used, in order, for /nicks (release 3.71)
        self.nick_trail: dict[str, list[str]] = {}
        self.last_mentioner: dict[
            str, str
        ] = {}  # channel (irc_lower) -> who last mentioned you, for /mentioned
        self.private_count = 0  # private messages since the program started, for /uptime (release 3.74)
        self.all_snoozed = 0.0  # /snoozeall (release 3.63): when every channel wakes
        # place (irc_lower) -> (nick, text, when) of recent messages, for /from (release 3.64);
        # when, in seconds since 1970, since release 3.94 (/whosaid)
        self.said_lines: dict[str, deque[tuple[str, str, float]]] = {}
        # Release 3.92, /waitfor: nicknames (irc_lower) to tell you about when they next speak.
        self.waiting_for: set[str] = set()
        # Release 3.93, /created: when each channel was made (seconds since 1970), and the
        # channels whose answer you are waiting for.
        self.channel_created: dict[str, float] = {}
        self.created_wanted: set[str] = set()  # asked: the modes reply that comes first is not shown
        self.created_asked: set[str] = set()  # its modes came: the 329 after them is said
        self.just_joined: set[str] = set()  # channels whose people are not counted yet (release 3.38)
        self.away_answered: set[str] = set()
        self.commands = ConnectionCommands(self)

    @property
    def name(self) -> str:
        return self.profile.name

    # ---- talking to the window ------------------------------------------------

    def log(self, text: str) -> None:
        logger.info("[%s] %s", self.name, text)

    def add_message(
        self,
        text: str,
        speak: bool = False,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
        place: str | None = None,
        where: str | None = None,
        when: datetime | None = None,
        hidden: bool = False,
        ref: MessageRef | None = None,
        who: tuple[str, str] | None = None,
    ) -> None:
        """Show a line. When there is more than one server, the window puts
        this server's name in front of it. Formatting codes are taken out, so
        they are not read aloud. place is the channel or conversation it belongs
        to, if any: what you chose with /speak there decides whether it is spoken
        and plays a sound. where is the channel or conversation whose window it
        goes in, if that is not place; your own messages are shown there, but
        /speak does not silence them. when is when it was sent: the server's time
        for the line being handled, if it gave one, or else now. History is shown
        but not spoken, and plays no sound. hidden (release 2.6, /channelnoise): it
        goes only in the review buffer, not the messages, and is not spoken. ref: which
        message it is, for replying, reacting and deleting (message_refs.py). who: for a
        chat message, (who sent it, the line without their name, or "" if it has none),
        for Alt+Shift+Up and Down and saying a name only once (releases 4.25 and 4.26)."""
        if self.replaying:
            speak, sound, mention = False, None, False
        if place:
            mode = self.speech_mode(place)
            # "friends" (release 6.4): mentions, and messages from your friends list.
            friend = mode == "friends" and bool(who and who[0] and self.notify.watching(who[0]))
            if mode == "off" or (mode in ("mentions", "friends") and not mention and not friend):
                speak, sound = False, None
        window = where if where is not None else place
        reading = read_codes if self.frame.settings.read_formatting else strip_codes  # release 2.12
        self.frame.add_message(
            reading(text),
            speak,
            chat,
            mention,
            sound,
            skippable,
            source=self,
            place=window,
            when=when or self.line_time,
            hidden=hidden,
            ref=ref,
            who=(who[0], reading(who[1]) if who[1] else "") if who else None,
        )

    def through(self) -> str:
        """ ", through Tor" and the like, when this server has a proxy that can be used."""
        try:
            chosen = proxy.parse_proxy(self.profile.proxy)
        except proxy.ProxyError:
            return ""  # what is wrong is said when connecting fails
        return f", through {chosen}" if chosen else ""

    def room_for(self, target: str, action: bool = False, kind: str = "PRIVMSG") -> int:
        """Bytes of text that fit in one message to target: the server's line can be
        512 bytes, with room left for your full address. /length uses it too (release 3.50)."""
        room = SEND_LIMIT - len(f"{kind} {sendable(target)} :".encode()) - len(self.nick) - ADDRESS_ROOM
        if action:
            room -= len("\x01ACTION \x01")
        return max(room, 100)

    def snooze(self, place: str, seconds: int) -> None:
        """/snooze (release 3.48): only mentions spoken in place for seconds; 0 wakes it."""
        if seconds:
            self.snoozed[irc_lower(place)] = time.time() + seconds
        else:
            self.snoozed.pop(irc_lower(place), None)

    def all_snoozed_until(self) -> float:
        """When /snoozeall (release 3.63) wakes every channel, or 0."""
        if self.all_snoozed and self.all_snoozed <= time.time():
            self.all_snoozed = 0.0
        return self.all_snoozed

    def snoozed_until(self, place: str) -> float:
        """When place wakes, or 0 if it is not snoozed. A channel is snoozed by
        /snooze, or with every channel by /snoozeall; a conversation only by /snooze."""
        if place[:1] in ("#", "&") and self.all_snoozed_until():
            return max(self.all_snoozed, self.place_snoozed_until(place))
        return self.place_snoozed_until(place)

    def place_snoozed_until(self, place: str) -> float:
        """When /snooze wakes place, or 0."""
        until = self.snoozed.get(irc_lower(place), 0.0)
        if until and until <= time.time():
            self.snoozed.pop(irc_lower(place), None)
            return 0.0
        return until

    def speech_mode(self, place: str) -> str:
        """What you chose with /speak for a channel or conversation: "all", "mentions" or "off".
        A snoozed one (/snooze, release 3.48) speaks only mentions until it wakes."""
        if (self.snoozed or self.all_snoozed) and self.snoozed_until(place):
            chosen = self.chosen_speech_mode(place)
            return "off" if chosen == "off" else "mentions"
        return self.chosen_speech_mode(place)

    def chosen_speech_mode(self, place: str) -> str:
        key = (self.profile.id, irc_lower(place))
        for server, where, mode in self.frame.settings.place_speech:
            if (server, where) == key:
                return mode
        return "all"

    def answer_away(self, nick: str) -> None:
        """Someone sent you a private message while you are away, and you chose to answer
        those (release 3.34): tell them, once until you are back. A notice, so programs
        that answer by themselves do not answer back."""
        key = irc_lower(nick)
        if key in self.away_answered:
            return
        self.away_answered.add(key)
        reason = self.away_reason or "Away from the computer"
        self.send_raw(f"NOTICE {nick} :I am away: {reason}")
        self.add_message(f"Told {nick} you are away: {reason}")

    def voice_for(self, place: str) -> tuple[str, int] | None:
        """The Windows voice and speed you chose with /channelvoice for a place (release 3.29)."""
        return place_voice(self.frame.settings.place_voices, self.profile.id, place)

    def is_mention(self, text: str, place: str = "") -> bool:
        """Whether text mentions you: your nickname, one of the words you chose in settings,
        or one of the words you chose for this channel only (release 3.24, /channelwords)."""
        settings = self.frame.settings
        words = (self.nick, *settings.mention_words)
        if place:
            words += place_words(settings.place_mentions, self.profile.id, place)
        return any(mentions(word, text) for word in words)

    def is_ignored(self, nick: str) -> bool:
        """Whether nick is on your ignore list (/ignore)."""
        key = irc_lower(nick)
        if self.ignored_until:
            for who, (until, _) in list(self.ignored_until.items()):
                if until <= time.time():
                    del self.ignored_until[who]  # the time is up: no longer ignored
            if key in self.ignored_until:
                return True
        return any(irc_lower(name) == key for name in self.frame.settings.ignored)

    def came_or_went(self, channel: str, nick: str, what: str) -> None:
        """Someone joined, left or quit a channel, for /joined (release 3.68). Not old history."""
        if not self.replaying and irc_lower(nick) != irc_lower(self.nick):
            self.comings.setdefault(irc_lower(channel), deque(maxlen=SPOKEN_KEPT)).append(
                (time.time(), nick, what)
            )

    def saw(self, nick: str, what: str) -> None:
        """Remember what someone last did, for /seen (release 3.46). Not old history."""
        if nick and not self.replaying and irc_lower(nick) != irc_lower(self.nick):
            self.seen[irc_lower(nick)] = (time.time(), nick, what)

    def count_message(self, place: str, nick: str, mention: bool = False) -> None:
        """One more message in a channel, for /stats (release 3.47)."""
        if self.replaying:
            return
        key = irc_lower(place)
        if key not in self.stats:
            self.stats[key] = Counter()
            self.stats_since[key] = time.time()
        self.stats[key][nick] += 1
        recent = self.spoken.get(key)
        if recent is None:
            recent = self.spoken[key] = deque(maxlen=SPOKEN_KEPT)
        recent.append((time.time(), nick))
        if mention:  # for /catchup (release 3.62) and /mentioned (release 3.72)
            self.last_mentioner[key] = nick
            self.mentioned.setdefault(key, deque(maxlen=SPOKEN_KEPT)).append(time.time())

    def is_hushed(self, nick: str) -> bool:
        """Whether nick is hushed (/hush, release 3.37): shown, but not spoken."""
        key = irc_lower(nick)
        if self.hushed_until:
            for who, (until, _) in list(self.hushed_until.items()):
                if until <= time.time():
                    del self.hushed_until[who]  # the time is up: spoken again (release 7.8)
            if key in self.hushed_until:
                return True
        return any(irc_lower(name) == key for name in self.frame.settings.hushed)

    def show_own(self, text: str, place: str | None = None, logged: str = "") -> None:
        """Show a message you sent. It is spoken only if you chose that, with
        "Speak your own messages", and quiet mode silences it only if you chose
        "Quiet mode also silences your own messages". logged is how it goes in
        place's chat log, if you keep logs.

        When the server echoes your messages back (echo-message, if you switched
        it on), nothing is shown now: it is shown when it comes back, by show_echo.
        Direct chats (=name) never come back from the server, so they are shown now."""
        if self.echoing() and not is_direct(place):
            return
        settings = self.frame.settings
        self.add_message(
            text, speak=settings.speak_own, skippable=settings.quiet_own, where=place, sound="sent"
        )
        if place and logged:
            self.log_chat(place, logged)

    def echoing(self) -> bool:
        """Whether the server sends your own messages back (IRCv3 echo-message)."""
        return self.frame.settings.echo_messages and self.caps.has("echo-message")

    def show_echo(self, kind: str, target: str, text: str, message: Message | None = None) -> None:
        """One of your own messages, as the server sent it back (or from history,
        or from another of your devices). kind is PRIVMSG or NOTICE. message is the
        line it came in, for its ID and what it replies to (releases 3.5 to 3.7)."""
        own = self.frame.settings
        note = self.message_actions.reply_note(message) if message else ""
        action = text.startswith("\x01ACTION ")
        if action:
            text = text[len("\x01ACTION ") :].rstrip("\x01")
        channel = target[:1] in ("#", "&")
        place = target if channel else self.open_query(target)
        if kind == "NOTICE":
            shown, logged = f"Notice to {target}: {text}", f"Notice from {self.nick}: {text}"
        elif action:
            shown = logged = f"* {self.nick}{note} {text}"
            shown = self.channel_label(target, shown) if channel else shown
        elif channel:
            shown, logged = self.channel_label(target, f"You{note}: {text}"), f"{self.nick}{note}: {text}"
        else:
            shown, logged = f"You to {target}{note}: {text}", f"{self.nick}{note}: {text}"
        ref = self.message_actions.ref(message, self.nick, place, text, own=True) if message else None
        self.add_message(
            shown, speak=own.speak_own, skippable=own.quiet_own, where=place, sound="sent", ref=ref
        )
        self.note_time(place)
        if not self.replaying:
            self.log_chat(place, logged)

    def log_chat(self, place: str, text: str) -> None:
        """Add a line to place's chat log, if you chose to keep logs in settings.
        If the log cannot be written, you hear that once. Conversations with services
        such as NickServ are never logged, as what you send them can be a password."""
        if not self.frame.settings.chat_logs or irc_lower(place).endswith("serv"):
            return
        if self.replaying:
            return  # history: it was logged when it first arrived, if you were here
        problem = chat_logs.write(self.profile.name, place, strip_codes(text), self.line_time)
        if problem and not self.log_problem_said:
            self.log_problem_said = True
            self.add_message(f"The chat log could not be written: {problem}.", speak=True)

    def channel_label(self, channel: str | None, text: str) -> str:
        """Put the channel name in front of a message when it helps.
        By default that is only once you are in more than one channel."""
        if not channel or channel[0] not in "#&":
            return text
        if self.frame.settings.always_label or len(self.joined) > 1:
            return channel.lstrip("#&") + ", " + text
        return text

    def note_links(self, text: str, nick: str, where: str) -> None:
        """Hand any web addresses in this text to the window, to be remembered."""
        urls = find_links(text)
        if urls:
            self.frame.add_links(urls, nick, where, self.name)

    def fire_script_event(self, event: str, **ctx: str) -> None:
        self.frame.fire_script_event(event, server=self.name, **ctx)

    # ---- where your typing goes: channels and private conversations ---------------

    def find_place(self, wanted: str) -> str | None:
        """A channel you are in, or a conversation you have open, as written."""
        key = irc_lower(wanted)
        for name in [*self.joined, *self.queries]:
            if irc_lower(name) == key:
                return name
        return None

    def switch_to(self, name: str, quiet: bool = False) -> None:
        """Type to this channel or conversation from now on. Its messages are read.
        Unless quiet, how many new messages it had is said, if you chose that (5.9)."""
        self.channel = name
        waiting = self.unread.pop(irc_lower(name), None)
        if waiting and waiting[0] and not quiet and self.frame.settings.move_counts:
            self.frame.moved_to(self, name, waiting[0], waiting[1])
        self.unread_lines.pop(irc_lower(name), None)
        self.mark_read(name, now=True)

    # ---- IRCv3: times, read markers, history and typing ------------------------------

    def note_time(self, place: str) -> None:
        """A message arrived in place: remember its time, for read markers."""
        stamp = self.line_stamp
        if stamp and stamp > self.latest.get(irc_lower(place), ""):
            remember(self.latest, irc_lower(place), stamp)

    def mark_read(self, place: str, now: bool = False) -> None:
        """Tell the server you have read place up to its newest message, so your
        other devices know (read-marker, if you switched it on). Unless now, at
        most once every MARK_READ_GAP seconds. Safe to call from the window."""
        if not (self.frame.settings.read_markers and self.caps.has(*READ_MARKER) and self.registered):
            return
        if is_direct(place):
            return  # a direct chat: the server knows nothing of it
        key = irc_lower(place)
        newest = self.latest.get(key, "")
        if not newest or newest <= self.read_up_to.get(key, ""):
            return
        if not now and time.time() - self.marked_at.get(key, 0.0) < MARK_READ_GAP:
            return
        remember(self.read_up_to, key, newest)
        remember(self.marked_at, key, time.time())
        self.send_raw(f"MARKREAD {place} timestamp={newest}")

    def read_elsewhere(self, place: str, stamp: str) -> None:
        """The server says place was read up to stamp, perhaps on another device."""
        key = irc_lower(place)
        if stamp > self.read_up_to.get(key, ""):
            remember(self.read_up_to, key, stamp)
        if stamp >= self.latest.get(key, "") and key in self.unread:
            self.unread.pop(key, None)
            self.unread_lines.pop(key, None)

    def ask_history(self, place: str, count: int | None = None, quiet: bool = True) -> bool:
        """Ask the server for place's latest messages. Only those since the newest
        already seen, if any were. Returns False if the server keeps no history."""
        if not self.caps.has(*CHATHISTORY) or is_direct(place):
            if not quiet:
                self.add_message("This server does not keep history for the program to ask for.", speak=True)
            return False
        count = max(1, min(count or HISTORY_COUNT, self.history_limit or HISTORY_MOST, HISTORY_MOST))
        since = self.latest.get(irc_lower(place))
        self.send_raw(f"CHATHISTORY LATEST {place} {'timestamp=' + since if since else '*'} {count}")
        return True

    def send_typing(self, place: str, state: str) -> None:
        """Tell place you are typing ("active") or stopped ("done"), if you switched
        that on and the server allows it. Called from the window."""
        if not (self.frame.settings.share_typing and self.caps.has("message-tags") and self.registered):
            return
        if is_direct(place):
            return
        key = irc_lower(place)
        if state == "active":
            if time.time() - self.typing_sent.get(key, 0.0) < TYPING_GAP:
                return
            remember(self.typing_sent, key, time.time())
        elif self.typing_sent.pop(key, None) is None or state == "sent":
            return  # nothing was said, or the message itself says you stopped
        self.send_raw(f"@+typing={state} TAGMSG {place}")

    def open_query(self, nick: str) -> str:
        """Open a private conversation with nick, if it is not open. Returns its name as written."""
        found = self.find_place(nick)
        if found is None:
            queries = [*self.queries, nick]
            while len(queries) > MAX_QUERIES:
                # A flood of new names: the oldest you are not talking in closes.
                oldest = next((q for q in queries if q != self.channel and q != nick), queries[0])
                queries.remove(oldest)
            self.queries = queries
            found = nick
        return found

    def close_query(self, nick: str) -> None:
        if is_direct(nick):
            chat = self.dcc.chat_with(nick)
            if chat is not None:
                self.dcc.close(chat)
        key = irc_lower(nick)
        self.queries = [q for q in self.queries if irc_lower(q) != key]
        self.unread.pop(key, None)
        self.unread_lines.pop(key, None)
        if self.channel and irc_lower(self.channel) == key:
            self.channel = self.joined[-1] if self.joined else None

    def rename_place(self, old: str, new: str) -> None:
        """Someone you have a conversation with changed their nickname."""
        key = irc_lower(old)
        self.queries = [new if irc_lower(q) == key else q for q in self.queries]
        if key in self.unread:
            count, mentioned, _ = self.unread.pop(key)
            self.unread[irc_lower(new)] = (count, mentioned, new)
        if key in self.unread_lines:
            self.unread_lines[irc_lower(new)] = self.unread_lines.pop(key)
        if self.channel and irc_lower(self.channel) == key:
            self.channel = new

    def note_unread(self, where: str, mention: bool, line: str = "") -> None:
        """A message arrived in where. Counted unless you are typing there now.
        line is how it reads, kept so Control+J can read the latest ones."""
        if self.frame.active is self and self.channel and irc_lower(self.channel) == irc_lower(where):
            self.mark_read(where)  # you are there, so it is read
            return
        key = irc_lower(where)
        count, mentioned, _ = self.unread.get(key, (0, 0, where))
        self.unread[key] = (count + 1, mentioned + mention, where)
        if line:
            self.unread_lines[key] = [*self.unread_lines.get(key, []), strip_codes(line)][-UNREAD_KEPT:]

    def status_text(self) -> str:
        """A short description, for /servers."""
        if self.connected:
            where = ", talking in " + self.channel if self.channel else ", not in a channel"
            return "connected as " + self.nick + where
        if self.running:
            return "connecting"
        return "not connected"

    # ---- what comes in, and what you type ---------------------------------------

    def handle_line(self, line: str) -> None:
        """One line from the server."""
        message = Message.parse(line)
        self.note_host(message.prefix)
        self.line_stamp = message.tags.get("time", "")
        self.line_time = server_time(self.line_stamp)
        try:
            self.events.handle(message)
        finally:
            self.line_time, self.line_stamp = None, ""
            self.replaying = None

    def note_host(self, prefix: str) -> None:
        """Remember the address someone's messages come from, so a file you offer them can
        be refused to anyone else (release 9.1). Only the newest MAX_HOSTS are kept."""
        nick, bang, rest = prefix.partition("!")
        if not bang or "@" not in rest:
            return
        key = irc_lower(nick)
        self.hosts.pop(key, None)
        self.hosts[key] = rest.rpartition("@")[2]
        while len(self.hosts) > MAX_HOSTS:
            del self.hosts[next(iter(self.hosts))]

    def handle_combined(self, message: Message) -> None:
        """A message put back together from a multiline batch (release 3.4), handled
        as if it had come as one line, at the time it was sent."""
        self.line_stamp = message.tags.get("time", "") or self.line_stamp
        self.line_time = server_time(self.line_stamp)
        self.events.handle(message)

    def handle_line_safely(self, line: str) -> None:
        """Handle one line, without letting a mistake in this program end the connection.
        A line that cannot be handled is written to the log and skipped."""
        try:
            self.handle_line(line)
        except Exception:
            # The log says what kind of line it was, not what it said: the line may
            # be someone's message, and the log is kept on disk.
            logger.exception(
                "[%s] Problem handling a %s line from the server (%d characters)",
                self.name,
                line_kind(line),
                len(line),
            )
            self.add_message("A line from the server could not be handled, so it was skipped.")

    def join_line(self, channel: str) -> str:
        """JOIN for channel, with its password if it has one."""
        key = self.channel_keys.get(irc_lower(channel), "")
        return "JOIN " + channel + (" " + key if key else "")

    def saved_keys(self) -> dict[str, str]:
        """The passwords of the channels in this server's settings."""
        return {irc_lower(name): key for name, key in parse_channel_keys(self.profile.channels) if key}

    def run_connect_commands(self) -> None:
        """Send this server's lines for after connecting, in order (release 2.3). Only
        commands for the server, such as /msg, /mode and /join, are run: they come only
        from your settings, never from a server or another person."""
        for line in command_lines(self.profile.connect_commands):
            name, _space, argument = line[1:].partition(" ")
            name = name.lower()
            if line.startswith("/") and name in CONNECT_ALLOWED:
                self.handle_command(name, argument.strip())
            else:
                self.add_message(
                    f"Not sent after connecting: {line}. Only commands for the server, "
                    "such as /msg, /mode and /join, can be.",
                    speak=True,
                )

    def regain_nick(self) -> None:
        """With REGAIN switched on and a password, and someone else has your nickname:
        ask NickServ to give it back. Only once the server has signed you in, so the
        password never goes to someone on a network without services who took the
        name NickServ."""
        wanted = self.profile.nick
        if not (self.profile.regain and self.profile.password) or irc_lower(self.nick) == irc_lower(wanted):
            return
        if not self.sign_in.signed_in:
            self.add_message(
                f"Someone has your nickname {wanted}, so you are {self.nick} for now. Did not ask "
                "NickServ for it back, as this server did not sign you in.",
                speak=True,
            )
            return
        self.send_raw(f"PRIVMSG NickServ :REGAIN {wanted} {self.profile.password}")
        self.add_message(
            f"Someone has your nickname {wanted}, so you are {self.nick} for now. "
            "Asked NickServ to give it back.",
            speak=True,
        )

    def handle_command(self, command: str, argument: str) -> bool:
        """Run a slash command on this server. Returns True if it was one of ours."""
        return self.commands.handle(command, argument)

    # ---- starting and stopping (called from the window) ----------------------------

    def start(self) -> None:
        """Connect, and keep reconnecting if the connection drops."""
        if self.running:
            return
        self.running = True
        self.fresh_start = True
        self.restart_requested = False
        self.attempts = 0
        self.failures = 0
        self.add_message("Connecting to " + self.profile.server + self.through() + "...", speak=True)
        self.task = network.submit(self.run())
        self.task.add_done_callback(self.report_crash)

    def stop(self) -> concurrent.futures.Future[None] | None:
        """Disconnect, and do not reconnect. Says goodbye to the server first.
        Returns the network task, which ends once the goodbye is done, so the
        window can wait for it when the program closes."""
        self.running = False
        self.connected = False
        network.call(self.finish)
        return self.task

    def request_reconnect(self, reason: str) -> None:
        """Drop the connection and connect again.
        reason is "settings" (start fresh from the saved settings) or "manual"."""
        network.call(self.restart, reason)

    def apply_settings(self) -> None:
        """Your settings changed: switch IRCv3 abilities on or off to match, if connected."""
        network.call(self.caps.apply_settings)

    def wake_up(self) -> None:
        """Try again now, instead of waiting for the next attempt."""
        network.call(self.end_wait)

    def apply_connection_changes(self, old: ServerProfile) -> None:
        """Make new server, nickname and channel settings take effect now.
        old is this server's profile from before the change."""
        new = self.profile
        sign_in_changed = (old.account, old.password, old.certificate) != (
            new.account,
            new.password,
            new.certificate,
        )
        if old.server != new.server or old.port != new.port or old.proxy != new.proxy:
            self.request_reconnect("settings")  # connects again, using the new sign-in details
            return
        if not self.connected:
            if (old.nick, old.channels) != (new.nick, new.channels):
                self.request_reconnect("settings")
            elif sign_in_changed:
                self.add_message(
                    "Sign-in details changed. They are used the next time this server connects.", speak=True
                )
            return
        if sign_in_changed:
            self.add_message(
                "Sign-in details changed. They are used the next time this server connects.", speak=True
            )
        if old.nick != new.nick:
            self.send_raw("NICK " + new.nick)
        old_channels = parse_channels(old.channels)
        new_channels = parse_channels(new.channels)
        old_lower = [c.lower() for c in old_channels]
        new_lower = [c.lower() for c in new_channels]
        self.channel_keys |= self.saved_keys()
        for channel in new_channels:
            if channel.lower() not in old_lower:
                self.send_raw(self.join_line(channel))
        for channel in old_channels:
            if channel.lower() not in new_lower and channel.lower() in [c.lower() for c in self.joined]:
                self.send_raw("PART " + channel)

    # ---- sending -------------------------------------------------------------------

    def send_chat(
        self, target: str, text: str, kind: str = "PRIVMSG", action: bool = False, tags: str = ""
    ) -> int:
        """Send a message, split into as many lines as it takes. A line to the
        server can only be 512 bytes, and the server adds your full address
        when passing it on, so each piece leaves room for that. A direct chat
        (=name) goes straight to that person instead. Returns how many parts it
        was sent in (release 2.7), or 0 if it could not be sent.

        Text may hold new lines (pasted lines, release 3.4). With multiline
        (multiline.py) it all goes as one message, and 1 is returned; otherwise
        each line is sent as above, one after another.

        tags (IRCv3) go on every line, such as "+draft/reply=..." on a reply (release 3.5)."""
        if is_direct(target):
            return self.dcc.send_chat(target, text.replace("\n", " "), action)  # False if it is not open
        target = sendable(target)
        if kind == "PRIVMSG" and not action:
            if len(self.refusable) > MAX_LAST_SENT:
                self.refusable.clear()
            self.refusable[irc_lower(target)] = text
        lines = [sendable(line) for line in text.split("\n")]
        room = self.room_for(target, action, kind)
        split = [split_text(line, room) for line in lines]
        if not action and (len(split) > 1 or len(split[0]) > 1):
            kept = [split_keeping_spaces(pieces, line) for pieces, line in zip(split, lines, strict=True)]
            if self.multiline.send(target, kind, kept, tags):
                return 1
        start = f"@{tags} " if tags else ""
        for pieces in split:
            for piece in pieces:
                self.send_raw(f"{start}{kind} {target} :" + (f"\x01ACTION {piece}\x01" if action else piece))
        return sum(len(pieces) for pieces in split)

    def send_raw(self, line: str) -> None:
        """Send one line to the server. Safe to call from any thread: lines are
        sent in the order they were given."""
        # A line break would make two lines, and IRC allows no NUL at all: some
        # servers would cut the line short there.
        line = sendable(line.replace("\r", "").replace("\n", "").replace("\0", ""))
        if self.writer is None:
            self.add_message("Not connected right now.", speak=True)
        elif network.in_loop():
            self.write(line)
        else:
            network.call(self.write, line)

    def write(self, line: str) -> None:
        writer = self.writer
        if writer is None:
            self.add_message("Not connected right now.", speak=True)
        elif self.saying_goodbye or writer.is_closing():
            self.add_message("Could not send. The connection may have dropped.")
        elif is_urgent(line) or not self.registered:
            # Answering the server and saying goodbye never wait, and nor does
            # signing in, which the server expects to be quick.
            self.pacer.take()
            writer.write((line + "\r\n").encode("utf-8"))
        elif not self.pacer.waiting and self.pacer.take():
            writer.write((line + "\r\n").encode("utf-8"))
        else:
            self.hold_back(line)

    def hold_back(self, line: str) -> None:
        """The flood guard: keep a line to send in a moment, after the ones already waiting."""
        pacer = self.pacer
        if len(pacer.waiting) >= MAX_WAITING:
            if not pacer.overflowed:
                pacer.overflowed = True
                self.add_message(
                    f"Too many lines are waiting to be sent ({MAX_WAITING}), so the rest were not sent. "
                    "A script may be sending too much: /timers off stops its timers.",
                    speak=True,
                )
            return
        pacer.waiting.append(line)
        if len(pacer.waiting) >= TELL_AT and not pacer.told:
            pacer.told = True
            self.add_message(
                f"Sending slowly so the server does not cut you off. {len(pacer.waiting)} lines are waiting.",
                speak=True,
            )
        if self.drain_handle is None:
            self.drain_handle = asyncio.get_running_loop().call_later(pacer.wait_time(), self.send_waiting)

    def send_waiting(self) -> None:
        """Send the held-back lines that may go now, and come back for the rest."""
        self.drain_handle = None
        writer, pacer = self.writer, self.pacer
        if writer is None or self.saying_goodbye or writer.is_closing():
            self.drop_waiting()
            return
        while pacer.waiting and pacer.take():
            writer.write((pacer.waiting.popleft() + "\r\n").encode("utf-8"))
        if pacer.waiting:
            self.drain_handle = asyncio.get_running_loop().call_later(pacer.wait_time(), self.send_waiting)
        else:
            pacer.overflowed = False
            if pacer.told:
                pacer.told = False
                self.add_message("All the waiting lines are sent.")

    def drop_waiting(self) -> None:
        """Forget the held-back lines, because the connection has ended. Says so if there were any."""
        if self.drain_handle is not None:
            self.drain_handle.cancel()
            self.drain_handle = None
        count = len(self.pacer.waiting)
        self.pacer = SendPacer(SEND_BURST, SEND_GAP)
        if count:
            self.add_message(
                ("1 line was" if count == 1 else f"{count} lines were") + " still waiting and not sent.",
                speak=True,
            )

    # ---- on the network thread -------------------------------------------------------

    def say_goodbye(self, text: str) -> None:
        """Send QUIT and let the server hang up. If it has not after a moment,
        close the connection anyway."""
        writer = self.writer
        if writer is None or self.saying_goodbye:
            return
        self.write("QUIT :" + text)
        self.drop_waiting()
        self.saying_goodbye = True
        asyncio.get_running_loop().call_later(GOODBYE_WAIT, writer.close)

    def finish(self) -> None:
        """Stop for good (stop has already marked this server as not running)."""
        self.say_goodbye("Goodbye")
        if self.connecting is not None:
            self.connecting.cancel()
        self.end_wait()

    def restart(self, reason: str) -> None:
        if reason == "settings":
            self.fresh_start = True
            self.restart_note = "Reconnecting with your new settings."
        else:
            self.restart_note = "Reconnecting."
        self.restart_requested = True
        self.log("Reconnect requested: " + reason)
        self.say_goodbye("Reconnecting")
        if self.connecting is not None:
            # Still trying to reach the server. Give up on that attempt and start
            # again, so the new settings are used straight away.
            self.connecting.cancel()
        self.end_wait()

    def end_wait(self) -> None:
        if self.wake is not None:
            self.wake.set()

    def report_crash(self, task: concurrent.futures.Future[None]) -> None:
        """If a mistake in this program ends the network task, say so instead of going quiet."""
        if task.cancelled() or task.exception() is None:
            return
        error = task.exception()
        logger.error("[%s] The connection stopped because of a problem", self.name, exc_info=error)
        self.running = False
        self.connected = False
        self.add_message(
            "The connection stopped because of a problem in this program. Type /connect to try again.",
            speak=True,
        )

    async def wait(self, seconds: float) -> None:
        """Wait before the next attempt, unless woken up sooner."""
        assert self.wake is not None
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self.wake.wait(), seconds)
        self.wake.clear()

    async def run(self) -> None:
        """Connect, read until the connection ends, then wait and connect again."""
        self.wake = asyncio.Event()
        delay = 5
        while self.running:
            got_in = await self.run_connection()
            self.connected = False
            if not self.running:
                return

            if self.restart_requested:
                self.restart_requested = False
                self.wake.clear()
                delay = 5
                self.add_message(self.restart_note, speak=True)
                continue

            if got_in:
                self.failures = 0
                delay = 5
                if self.server_said:
                    # The server said why, for example a ban, so that is worth hearing.
                    what = f"Disconnected. The server said: {self.server_said}."
                else:
                    self.add_message("Reason: " + self.last_reason + ".")
                    what = "Disconnected from the server."
                self.add_message(f"{what} Reconnecting in {delay} seconds.", speak=True, sound="disconnect")
                self.fire_script_event("DISCONNECT")
            else:
                self.failures += 1
                # Speak the first few failures, then only now and then,
                # so a long outage does not talk non-stop.
                speak_it = self.failures <= 2 or self.failures % 10 == 0
                if self.server_said:
                    what = "The server closed the connection: " + self.server_said + "."
                elif self.connect_problem:
                    what = self.connect_problem
                elif self.reached:
                    what = "The server closed the connection before you were signed in."
                else:
                    what = "Could not reach the server."
                self.add_message(f"{what} Trying again in {delay} seconds.", speak=speak_it)

            await self.wait(delay)
            if self.restart_requested:
                self.restart_requested = False
                delay = 5
                self.add_message(self.restart_note, speak=True)
            elif not got_in:
                delay = min(delay * 2, 60)

    async def run_connection(self) -> bool:
        """One connection from start to finish.
        Returns True if the server welcomed us before the connection ended."""
        if self.fresh_start:
            # First connection, or new settings: use the saved nickname and channels.
            self.nick = self.profile.nick
            channels = parse_channels(self.profile.channels)
            self.channel_keys = {}
            wanted, self.start_place = self.start_place, None  # where you left off (release 8.5)
            is_channel = bool(wanted) and wanted[:1] in ("#", "&")
            if wanted and is_channel and irc_lower(wanted) not in [irc_lower(c) for c in channels]:
                channels.append(wanted)
            self.last_joined = []
            self.last_channel = None
        else:
            # Reconnecting after a drop: go back to the same channels, and
            # make the channel you were typing to the current one again.
            # This remembers across failed attempts too, not just one drop.
            channels = list(self.last_joined) or parse_channels(self.profile.channels)
            wanted = self.last_channel
        self.fresh_start = False
        self.channel_keys |= self.saved_keys()
        self.rejoin = channels
        self.joined = []
        self.members.clear()
        self.channel_settings.stop()
        self.channel = None
        self.pending_switch = wanted.lower() if wanted else None
        self.connected = False
        self.registered = False

        self.server_said = ""
        self.connect_problem = ""
        self.reached = False
        self.nick_tries = 0
        self.alt_tries = 0

        if self.attempts > 0:
            self.add_message("Connecting to " + self.profile.server + self.through() + "...")
        self.attempts += 1
        self.log(f"Connecting to {self.profile.server} port {self.profile.port} as {self.nick}")

        opened = await self.open()
        if opened is None:
            return False
        reader, writer = opened
        self.reached = True
        self.writer = writer
        self.drop_waiting()  # a fresh start for the flood guard
        self.saying_goodbye = False
        try:
            self.caps.start()  # asks what the server can do, and signs in if a password is saved
            self.send_raw("NICK " + self.nick)
            self.send_raw(user_line(self.nick))
            reason = await self.read_lines(reader)
        finally:
            self.writer = None
            self.channel_list.stopped()
            self.notify.stop()
            self.away_by_hand = self.auto_away = self.auto_back = self.marked_away = False
            self.away_answered.clear()
            self.drop_waiting()
            writer.close()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(writer.wait_closed(), GOODBYE_WAIT)
        self.last_reason = self.server_said or reason
        self.log("Connection ended: " + reason + (" (was connected)" if self.registered else ""))
        if self.registered:
            self.last_joined = list(self.joined)
            self.last_channel = self.channel
        return self.registered

    async def open(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter] | None:
        """Reach the server. Returns None if that failed, or was called off by
        stop or request_reconnect while it was still going on."""
        profile = self.profile
        if profile.trust_own_certificate:
            opening = open_stream(
                profile.server, profile.port, profile.certificate, profile.proxy, trust_own=True
            )
        else:
            opening = open_stream(profile.server, profile.port, profile.certificate, profile.proxy)
        self.connecting = asyncio.ensure_future(opening)
        try:
            reader, writer = await asyncio.wait_for(self.connecting, CONNECT_TIMEOUT)
        except asyncio.CancelledError:
            if not self.connecting.cancelled():
                raise  # this whole task is being cancelled, not just the attempt
            self.log("Stopped trying to connect")
            return None
        except Exception as error:
            self.log("Could not connect: " + repr(error))
            explained = explain_connect_error(error, self.profile.server, self.profile.port)
            if explained:
                self.connect_problem = explained  # said when the attempt is reported
            else:
                self.add_message("Could not connect: " + describe(error))
            return None
        finally:
            self.connecting = None
        if self.restart_requested or not self.running:
            # Called off just as the connection opened.
            writer.close()
            return None
        problem = self.check_own_certificate(writer)
        if problem:
            self.log("Refused the server's own certificate")
            self.connect_problem = problem
            writer.close()
            return None
        return reader, writer

    def check_own_certificate(self, writer: asyncio.StreamWriter) -> str:
        """With "Accept this server's own certificate" (release 3.2): a connection
        let through unchecked must show the certificate remembered for the server,
        or is remembered now, the first time. Returns why it is refused, or blank."""
        secured = writer.get_extra_info("ssl_object")
        if not isinstance(secured, ssl.SSLObject) or secured.context.check_hostname:
            return ""  # checked the usual way, or not secure at all (only in the tests)
        server, port = self.profile.server, self.profile.port
        der = secured.getpeercert(binary_form=True)
        if not der:
            return f"Could not connect to {server} securely: it showed no certificate."
        status, seen = known_certificates.check(server, port, der)
        if status == "new":
            self.add_message(
                f"No authority vouches for {server}'s certificate, so it was accepted as you chose, "
                f"and remembered. Its fingerprint starts {seen[:11]}.",
                speak=True,
            )
        elif status == "changed":
            return (
                f"Could not connect to {server}: its certificate is not the one remembered the first time. "
                "Someone may be pretending to be the server. If its owner says they changed it, "
                "type /forgetcertificate and connect again."
            )
        return ""

    def server_certificate(self) -> str:
        """/servercertificate (release 3.3): the whole fingerprint of the certificate
        the server showed on this connection, and whether an authority vouches for it."""
        name = self.profile.name
        writer = self.writer
        extra = getattr(writer, "get_extra_info", None)  # a test's pretend connection has none
        secured = extra("ssl_object") if extra is not None else None
        if not isinstance(secured, ssl.SSLObject):
            return f"Not connected to {name}, so there is no certificate to show."
        der = secured.getpeercert(binary_form=True)
        if not der:
            return f"{name} showed no certificate."
        seen = known_certificates.fingerprint(der)
        if secured.context.check_hostname:
            who = "An authority your computer trusts vouches for it."
        else:
            who = "No authority vouches for it: it is the one you accepted and remembered."
        return f"The fingerprint of {name}'s certificate (SHA-256) is {seen}. {who}"

    async def read_lines(self, reader: asyncio.StreamReader) -> str:
        """Handle lines until the connection ends. Returns why it ended."""
        last_heard = time.monotonic()
        pinged = False
        while True:
            try:
                raw = await asyncio.wait_for(reader.readline(), POLL_SECONDS)
            except TimeoutError:
                # Nothing arrived for a few seconds. That is normal, unless it lasts.
                if self.saying_goodbye:
                    continue
                self.caps.check_timeout()
                self.notify.tick()
                quiet = time.monotonic() - last_heard
                if quiet > DEAD_AFTER:
                    return f"no reply from the server for {int(quiet)} seconds"
                if quiet > PING_AFTER and not pinged:
                    pinged = True
                    self.send_raw("PING :keepalive")
                continue
            except ValueError:
                continue  # a line longer than LINE_LIMIT, which was thrown away
            except ssl.SSLError as error:
                return "secure connection error: " + describe(error)
            except OSError as error:
                return "network error: " + describe(error)
            if not raw.endswith(b"\n"):
                # The connection has closed. Anything after the last line break is not a whole line.
                return "you disconnected" if self.saying_goodbye else "the server closed the connection"
            last_heard = time.monotonic()
            pinged = False
            if self.saying_goodbye:
                continue  # the rest is only read so the goodbye is not lost
            line = raw.rstrip(b"\r\n")
            if line:
                self.handle_line_safely(decode_line(line))
                self.notify.tick()
