"""One connection to one IRC server.

Everything that belongs to a single server lives here: your nickname on it,
the channels you are in, the channel you are typing to, and its own network
thread, so a problem with one server never affects another. The network code
is in connection.py, what the server says is handled in irc_events.py, and the
slash commands for one server are in connection_commands.py."""

import socket
import threading

from simple_irc.network.connection import ConnectionMixin
from simple_irc.network.connection_commands import ConnectionCommandsMixin
from simple_irc.network.ctcp import CtcpMixin
from simple_irc.network.irc_events import EventsMixin
from simple_irc.network.sasl_login import SaslMixin
from simple_irc.protocol.links import find_links
from simple_irc.settings.settings_store import log_event


class ServerConnection(
    ConnectionMixin, EventsMixin, ConnectionCommandsMixin, SaslMixin, CtcpMixin
):
    """One server. The main window keeps a list of these."""

    def __init__(self, frame, profile):
        self.frame = frame        # the main window, used for showing messages
        self.profile = profile    # this server's name, address, nickname and channels
        self.nick = profile["nick"]
        self.channel = None       # the channel your typing goes to, on this server
        self.joined = []          # every channel you are in, on this server
        self.pending_switch = None
        # Connection state, used by the reconnect logic.
        self.connected = False         # True once the server has welcomed you
        self.registered = False
        self.fresh_start = True        # True means "use the saved settings for nick and channels"
        self.restart_requested = False
        self.restart_note = ""
        self.attempts = 0
        self.failures = 0
        self.rejoin = []
        self.last_joined = []          # where you were when the last good connection ended
        self.last_channel = None
        self.last_reason = ""
        self.cap_state = "done"        # signing in: done, listing, requested or authenticating
        self.cap_started = 0.0
        self.cap_offered = {}
        self.ctcp_times = []           # when we last answered CTCP requests
        self.wake = threading.Event()  # wakes the network thread from its wait
        self.sock = None
        self.running = False           # True from start() until stop()
        self.send_lock = threading.Lock()
        self.thread = None

    @property
    def name(self):
        return self.profile["name"]

    @property
    def settings(self):
        """The general settings, plus this server's own address, nickname and channels."""
        merged = dict(self.frame.settings)
        merged.update(self.profile)
        return merged

    def log(self, text):
        log_event("[%s] %s" % (self.name, text))

    def add_message(self, text, speak=False, chat=False, mention=False,
                    sound=None, skippable=False):
        """Show a line. When there is more than one server, the window puts
        this server's name in front of it."""
        self.frame.add_message(text, speak, chat, mention, sound, skippable, source=self)

    def note_links(self, text, nick, where):
        """Hand any web addresses in this text to the window, to be remembered."""
        urls = find_links(text)
        if urls:
            self.frame.add_links(urls, nick, where, self.name)

    def fire_script_event(self, event, **ctx):
        self.frame.fire_script_event(event, server=self.name, **ctx)

    def start(self):
        """Connect, and keep reconnecting if the connection drops."""
        if self.running:
            return
        self.running = True
        self.fresh_start = True
        self.restart_requested = False
        self.attempts = 0
        self.failures = 0
        self.wake.clear()
        self.add_message("Connecting to " + self.settings["server"] + "...", speak=True)
        self.thread = threading.Thread(target=self.network_loop, daemon=True)
        self.thread.start()

    def stop(self):
        """Disconnect, and do not reconnect."""
        self.running = False
        connection = self.sock  # keep our own copy, the network thread may clear self.sock
        if connection:
            self.send_raw("QUIT :Goodbye")
            with self.send_lock:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    connection.close()
                except OSError:
                    pass
        self.connected = False
        self.wake.set()

    def status_text(self):
        """A short description, for /servers."""
        if self.connected:
            where = ", talking in " + self.channel if self.channel else ", not in a channel"
            return "connected as " + self.nick + where
        if self.running:
            return "connecting"
        return "not connected"
