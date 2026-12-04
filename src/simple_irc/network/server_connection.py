"""One connection to one IRC server.

Everything that belongs to a single server lives here: your nickname on it,
the channels you are in, the channel you are typing to, and its own network
thread, so a problem with one server never affects another.

This file connects, notices a dead connection, reconnects automatically and
sends lines. The rest is done by helpers that each look after one job:
  irc_events.py           what to do with each line the server sends
  sasl_login.py           signing in while connecting
  ctcp.py                 answering CTCP requests
  connection_commands.py  the slash commands for one server"""

from __future__ import annotations

import contextlib
import logging
import socket
import ssl
import threading
import time
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from simple_irc.network.connection_commands import ConnectionCommands
from simple_irc.network.ctcp import CtcpResponder
from simple_irc.network.irc_events import EventHandler
from simple_irc.network.sasl_login import SignIn
from simple_irc.protocol.irc_protocol import decode_line, parse_channels
from simple_irc.protocol.links import find_links
from simple_irc.protocol.message import Message

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import ServerProfile, Settings

logger = logging.getLogger(__name__)

# How the client notices a dead connection. When Wi-Fi drops, the connection does
# not close, it just goes silent, so the client has to check for itself.
POLL_SECONDS = 10  # wake up this often to check on the connection
PING_AFTER = 45  # after this many quiet seconds, ask the server "are you there?"
DEAD_AFTER = 90  # after this many quiet seconds, give up and reconnect
CLOSE_DELAY = 0.5  # seconds between shutting a connection and closing it, see hang_up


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
    ) -> None: ...

    def add_links(self, urls: list[str], nick: str, where: str, server: str) -> None: ...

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
        self.wake = threading.Event()  # wakes the network thread from its wait
        self.sock: socket.socket | None = None
        self.running = False  # True from start() until stop()
        self.send_lock = threading.Lock()
        self.thread: threading.Thread | None = None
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
    ) -> None:
        """Show a line. When there is more than one server, the window puts
        this server's name in front of it."""
        self.frame.add_message(text, speak, chat, mention, sound, skippable, source=self)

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

    def handle_command(self, command: str, argument: str) -> bool:
        """Run a slash command on this server. Returns True if it was one of ours."""
        return self.commands.handle(command, argument)

    # ---- starting and stopping ----------------------------------------------------

    def start(self) -> None:
        """Connect, and keep reconnecting if the connection drops."""
        if self.running:
            return
        self.running = True
        self.fresh_start = True
        self.restart_requested = False
        self.attempts = 0
        self.failures = 0
        self.wake.clear()
        self.add_message("Connecting to " + self.profile.server + "...", speak=True)
        self.thread = threading.Thread(target=self.network_loop, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        """Disconnect, and do not reconnect."""
        connection = self.sock  # keep our own copy, the network thread may clear self.sock
        if connection:
            # Say goodbye before marking this server as stopped. Once it is marked,
            # the network thread may end the connection, and the QUIT would be lost.
            self.send_raw("QUIT :Goodbye")
            self.hang_up(connection)
        self.running = False
        self.connected = False
        self.wake.set()

    def request_reconnect(self, reason: str) -> None:
        """Drop the connection and connect again.
        reason is "settings" (start fresh from the saved settings) or "manual"."""
        if reason == "settings":
            self.fresh_start = True
            self.restart_note = "Reconnecting with your new settings."
        else:
            self.restart_note = "Reconnecting."
        self.restart_requested = True
        self.log("Reconnect requested: " + reason)
        connection = self.sock  # keep our own copy, the network thread may clear self.sock
        if connection:
            self.send_raw("QUIT :Reconnecting")
            self.hang_up(connection)
        self.wake.set()

    def apply_connection_changes(self, old: ServerProfile) -> None:
        """Make new server, nickname and channel settings take effect now.
        old is this server's profile from before the change."""
        new = self.profile
        sign_in_changed = (old.account, old.password) != (new.account, new.password)
        if old.server != new.server or old.port != new.port:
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

    # ---- the network itself -----------------------------------------------------------

    def send_raw(self, line: str) -> None:
        line = line.replace("\r", "").replace("\n", "")
        if not self.sock:
            self.add_message("Not connected right now.", speak=True)
            return
        try:
            with self.send_lock:
                if self.sock:
                    self.sock.sendall((line + "\r\n").encode("utf-8"))
        except OSError:
            self.add_message("Could not send. The connection may have dropped.")

    def hang_up(self, connection: socket.socket) -> None:
        """End a connection from the window's side, keeping what was just sent.

        Only our sending side is shut straight away. That tells the server we
        are finished, after the lines already sent, such as QUIT. The connection
        is closed a moment later. Closing it at once can lose the QUIT: on
        Windows, closing a connection while lines from the server are still
        waiting to be read aborts it, and lines not yet delivered are thrown
        away. Closing also wakes the network thread, which then stops."""
        with self.send_lock, contextlib.suppress(OSError):
            connection.shutdown(socket.SHUT_WR)
        timer = threading.Timer(CLOSE_DELAY, self.close_quietly, (connection,))
        timer.daemon = True
        timer.start()

    def close_quietly(self, connection: socket.socket) -> None:
        with self.send_lock, contextlib.suppress(OSError):
            connection.close()

    def network_loop(self) -> None:
        """Connect, read until the connection ends, then wait and connect again."""
        delay = 5
        while self.running:
            got_in = self.run_connection()
            self.connected = False
            with self.send_lock:
                self.sock = None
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
                self.add_message("Reason: " + self.last_reason + ".")
                self.add_message(
                    f"Disconnected from the server. Reconnecting in {delay} seconds.",
                    speak=True,
                    sound="disconnect",
                )
                self.fire_script_event("DISCONNECT")
            else:
                self.failures += 1
                # Speak the first few failures, then only now and then,
                # so a long outage does not talk non-stop.
                speak_it = self.failures <= 2 or self.failures % 10 == 0
                self.add_message(
                    f"Could not reach the server. Trying again in {delay} seconds.",
                    speak=speak_it,
                )

            self.wake.wait(delay)
            self.wake.clear()
            if self.restart_requested:
                self.restart_requested = False
                delay = 5
                self.add_message(self.restart_note, speak=True)
            elif not got_in:
                delay = min(delay * 2, 60)

    def run_connection(self) -> bool:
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
        self.channel = None
        self.pending_switch = wanted.lower() if wanted else None
        self.connected = False
        self.registered = False

        if self.attempts > 0:
            self.add_message("Connecting to " + self.profile.server + "...")
        self.attempts += 1
        self.log(f"Connecting to {self.profile.server} port {self.profile.port} as {self.nick}")

        try:
            context = ssl.create_default_context()
            raw = socket.create_connection((self.profile.server, self.profile.port), timeout=30)
            connection = context.wrap_socket(raw, server_hostname=self.profile.server)
            # Wake up every few seconds to check the connection is still alive.
            connection.settimeout(POLL_SECONDS)
            with self.send_lock:
                self.sock = connection
        except Exception as error:
            self.add_message("Could not connect: " + str(error))
            self.log("Could not connect: " + repr(error))
            return False

        self.sign_in.start()  # asks about signing in, only if a password is saved
        self.send_raw("NICK " + self.nick)
        self.send_raw("USER apple 0 * :Apple")

        buffer = b""
        last_heard = time.time()
        pinged = False
        reason = "the server closed the connection"
        while self.running:
            try:
                data = connection.recv(4096)
            except (TimeoutError, ssl.SSLError) as error:
                if isinstance(error, ssl.SSLError) and "timed out" not in str(error):
                    reason = "secure connection error: " + str(error)
                    break
                # Nothing arrived for a few seconds. That is normal, unless it lasts.
                self.sign_in.check_timeout()
                quiet = time.time() - last_heard
                if quiet > DEAD_AFTER:
                    reason = f"no reply from the server for {int(quiet)} seconds"
                    break
                if quiet > PING_AFTER and not pinged:
                    pinged = True
                    self.send_raw("PING :keepalive")
                continue
            except OSError as error:
                reason = "network error: " + str(error)
                break
            if not data:
                break
            last_heard = time.time()
            pinged = False
            # Keep the raw bytes until a whole line has arrived, then decode it.
            # Decoding each packet separately would break a character that was
            # split between two packets.
            buffer += data
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.rstrip(b"\r")
                if line:
                    self.handle_line_safely(decode_line(line))

        with self.send_lock, contextlib.suppress(OSError):
            connection.close()
        self.last_reason = reason
        self.log("Connection ended: " + reason + (" (was connected)" if self.registered else ""))
        if self.registered:
            self.last_joined = list(self.joined)
            self.last_channel = self.channel
        return self.registered

    def handle_line_safely(self, line: str) -> None:
        """Handle one line, without letting a mistake in this program end the connection.
        A line that cannot be handled is written to the log and skipped."""
        try:
            self.handle_line(line)
        except Exception:
            logger.exception("[%s] Problem handling a line from the server: %r", self.name, line)
            self.add_message("A line from the server could not be handled, so it was skipped.")
