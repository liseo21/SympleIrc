"""One connection to one IRC server.

Everything that belongs to a single server lives here: your nickname on it,
the channels you are in, the channel you are typing to, and its own network
thread, so a problem with one server never affects another. The network code
is in connection.py, what the server says is handled in irc_events.py, and the
slash commands for one server are in connection_commands.py."""

from __future__ import annotations

import logging
import socket
import threading
from typing import TYPE_CHECKING

from simple_irc.network.connection import ConnectionMixin
from simple_irc.network.connection_commands import ConnectionCommandsMixin
from simple_irc.network.ctcp import CtcpMixin
from simple_irc.network.irc_events import EventsMixin
from simple_irc.network.sasl_login import SaslMixin, SignIn
from simple_irc.protocol.links import find_links

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import ServerProfile
    from simple_irc.ui.main_window import MainFrame

logger = logging.getLogger(__name__)


class ServerConnection(ConnectionMixin, EventsMixin, ConnectionCommandsMixin, SaslMixin, CtcpMixin):
    """One server. The main window keeps a list of these."""

    def __init__(self, frame: MainFrame, profile: ServerProfile) -> None:
        self.frame = frame  # the main window, used for showing messages
        self.profile = profile  # this server's name, address, nickname and channels
        self.nick = profile.nick
        self.channel: str | None = None  # the channel your typing goes to, on this server
        self.joined: list[str] = []  # every channel you are in, on this server
        self.pending_switch: str | None = None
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
        self.cap_state = SignIn.DONE  # how far signing in has got
        self.cap_started = 0.0
        self.cap_offered: dict[str, str] = {}
        self.ctcp_times: list[float] = []  # when we last answered CTCP requests
        self.wake = threading.Event()  # wakes the network thread from its wait
        self.sock: socket.socket | None = None
        self.running = False  # True from start() until stop()
        self.send_lock = threading.Lock()
        self.thread: threading.Thread | None = None

    @property
    def name(self) -> str:
        return self.profile.name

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

    def note_links(self, text: str, nick: str, where: str) -> None:
        """Hand any web addresses in this text to the window, to be remembered."""
        urls = find_links(text)
        if urls:
            self.frame.add_links(urls, nick, where, self.name)

    def fire_script_event(self, event: str, **ctx: str) -> None:
        self.frame.fire_script_event(event, server=self.name, **ctx)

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

    def status_text(self) -> str:
        """A short description, for /servers."""
        if self.connected:
            where = ", talking in " + self.channel if self.channel else ", not in a channel"
            return "connected as " + self.nick + where
        if self.running:
            return "connecting"
        return "not connected"
