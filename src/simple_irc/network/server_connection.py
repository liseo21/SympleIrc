"""One connection to one IRC server.

Everything that belongs to a single server lives here: your nickname on it,
the channels you are in, and the channel you are typing to. The connection
itself runs on the network thread (event_loop.py), where every server has its
own task, so a problem with one server never affects another.

This file connects, notices a dead connection, reconnects automatically and
sends lines. The rest is done by helpers that each look after one job:
  irc_events.py           what to do with each line the server sends
  sasl_login.py           signing in while connecting
  send_pacer.py           the flood guard, which paces the lines sent
  ctcp.py                 answering CTCP requests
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
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from simple_irc.network import client_certificate, proxy
from simple_irc.network.channel_members import ChannelMembers
from simple_irc.network.connection_commands import ConnectionCommands
from simple_irc.network.ctcp import CtcpResponder
from simple_irc.network.event_loop import network
from simple_irc.network.irc_events import EventHandler
from simple_irc.network.sasl_login import SignIn
from simple_irc.network.send_pacer import BURST, GAP, MAX_WAITING, TELL_AT, SendPacer, is_urgent
from simple_irc.protocol.irc_protocol import (
    decode_line,
    irc_lower,
    mentions,
    parse_channels,
    sendable,
    split_text,
    strip_codes,
)
from simple_irc.protocol.links import find_links
from simple_irc.protocol.message import Message
from simple_irc.settings import chat_logs

if TYPE_CHECKING:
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
ADDRESS_ROOM = 80  # room for the !user@host the server puts in front of your nickname
SEND_BURST = BURST  # the flood guard: lines that go straight away (see send_pacer.py)
SEND_GAP = GAP  # then one line every this many seconds
UNREAD_KEPT = 5  # missed messages kept for each place, which Control+J reads


async def open_stream(
    host: str, port: int, certificate: str = "", through: str = ""
) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Open a secure connection to a server, showing it your certificate if you
    have one (for signing in without a password). through is the server's proxy,
    if it has one (proxy.py): the connection is made secure end to end, through it.
    The tests swap this for a plain one."""
    context = ssl.create_default_context()
    if certificate:
        client_certificate.load_into(context, certificate)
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
    ) -> None: ...

    def add_links(self, urls: list[str], nick: str, where: str, server: str) -> None: ...

    @property
    def active(self) -> ServerConnection | None: ...

    def fire_script_event(self, event: str, **ctx: str) -> None: ...


class ServerConnection:
    """One server. The main window keeps a list of these."""

    def __init__(self, frame: Window, profile: ServerProfile) -> None:
        self.frame = frame  # the main window, used for showing messages
        self.profile = profile  # this server's name, address, nickname and channels
        self.nick = profile.nick
        self.channel: str | None = None  # the channel your typing goes to, on this server
        self.joined: list[str] = []  # every channel you are in, on this server
        self.pending_switch: str | None = None  # a channel to type to once it is joined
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
        # The helpers.
        self.events = EventHandler(self)
        self.sign_in = SignIn(self)
        self.ctcp = CtcpResponder(self)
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
    ) -> None:
        """Show a line. When there is more than one server, the window puts
        this server's name in front of it. Formatting codes are taken out, so
        they are not read aloud. place is the channel or conversation it belongs
        to, if any: what you chose with /speak there decides whether it is spoken
        and plays a sound. where is the channel or conversation whose window it
        goes in, if that is not place; your own messages are shown there, but
        /speak does not silence them."""
        if place:
            mode = self.speech_mode(place)
            if mode == "off" or (mode == "mentions" and not mention):
                speak, sound = False, None
        window = where if where is not None else place
        self.frame.add_message(
            strip_codes(text), speak, chat, mention, sound, skippable, source=self, place=window
        )

    def through(self) -> str:
        """ ", through Tor" and the like, when this server has a proxy that can be used."""
        try:
            chosen = proxy.parse_proxy(self.profile.proxy)
        except proxy.ProxyError:
            return ""  # what is wrong is said when connecting fails
        return f", through {chosen}" if chosen else ""

    def speech_mode(self, place: str) -> str:
        """What you chose with /speak for a channel or conversation: "all", "mentions" or "off"."""
        key = (self.profile.id, irc_lower(place))
        for server, where, mode in self.frame.settings.place_speech:
            if (server, where) == key:
                return mode
        return "all"

    def is_mention(self, text: str) -> bool:
        """Whether text mentions you: your nickname, or one of the words you chose in settings."""
        return any(mentions(word, text) for word in (self.nick, *self.frame.settings.mention_words))

    def is_ignored(self, nick: str) -> bool:
        """Whether nick is on your ignore list (/ignore)."""
        key = irc_lower(nick)
        return any(irc_lower(name) == key for name in self.frame.settings.ignored)

    def show_own(self, text: str, place: str | None = None, logged: str = "") -> None:
        """Show a message you sent. It is spoken only if you chose that, with
        "Speak your own messages", and quiet mode silences it only if you chose
        "Quiet mode also silences your own messages". logged is how it goes in
        place's chat log, if you keep logs."""
        settings = self.frame.settings
        self.add_message(text, speak=settings.speak_own, skippable=settings.quiet_own, where=place)
        if place and logged:
            self.log_chat(place, logged)

    def log_chat(self, place: str, text: str) -> None:
        """Add a line to place's chat log, if you chose to keep logs in settings.
        If the log cannot be written, you hear that once. Conversations with services
        such as NickServ are never logged, as what you send them can be a password."""
        if not self.frame.settings.chat_logs or irc_lower(place).endswith("serv"):
            return
        problem = chat_logs.write(self.profile.name, place, strip_codes(text))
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

    def switch_to(self, name: str) -> None:
        """Type to this channel or conversation from now on. Its messages are read."""
        self.channel = name
        self.unread.pop(irc_lower(name), None)
        self.unread_lines.pop(irc_lower(name), None)

    def open_query(self, nick: str) -> str:
        """Open a private conversation with nick, if it is not open. Returns its name as written."""
        found = self.find_place(nick)
        if found is None:
            self.queries = [*self.queries, nick]
            found = nick
        return found

    def close_query(self, nick: str) -> None:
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
        self.events.handle(Message.parse(line))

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
        for channel in new_channels:
            if channel.lower() not in old_lower:
                self.send_raw("JOIN " + channel)
        for channel in old_channels:
            if channel.lower() not in new_lower and channel.lower() in [c.lower() for c in self.joined]:
                self.send_raw("PART " + channel)

    # ---- sending -------------------------------------------------------------------

    def send_chat(self, target: str, text: str, kind: str = "PRIVMSG", action: bool = False) -> None:
        """Send a message, split into as many lines as it takes. A line to the
        server can only be 512 bytes, and the server adds your full address
        when passing it on, so each piece leaves room for that."""
        target, text = sendable(target), sendable(text)
        room = SEND_LIMIT - len(f"{kind} {target} :".encode()) - len(self.nick) - ADDRESS_ROOM
        if action:
            room -= len("\x01ACTION \x01")
        for piece in split_text(text, max(room, 100)):
            self.send_raw(f"{kind} {target} :" + (f"\x01ACTION {piece}\x01" if action else piece))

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
            wanted = None
            self.last_joined = []
            self.last_channel = None
        else:
            # Reconnecting after a drop: go back to the same channels, and
            # make the channel you were typing to the current one again.
            # This remembers across failed attempts too, not just one drop.
            channels = list(self.last_joined) or parse_channels(self.profile.channels)
            wanted = self.last_channel
        self.fresh_start = False
        self.rejoin = channels
        self.joined = []
        self.members.clear()
        self.channel = None
        self.pending_switch = wanted.lower() if wanted else None
        self.connected = False
        self.registered = False

        self.server_said = ""
        self.connect_problem = ""
        self.reached = False
        self.nick_tries = 0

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
            self.sign_in.start()  # asks about signing in, only if a password is saved
            self.send_raw("NICK " + self.nick)
            self.send_raw("USER apple 0 * :Apple")
            reason = await self.read_lines(reader)
        finally:
            self.writer = None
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
        self.connecting = asyncio.ensure_future(
            open_stream(profile.server, profile.port, profile.certificate, profile.proxy)
        )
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
        return reader, writer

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
                self.sign_in.check_timeout()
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
