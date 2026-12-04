"""The network side: connecting, noticing a dead connection, reconnecting
automatically, and sending lines to the server."""

from __future__ import annotations

import contextlib
import socket
import ssl
import threading
import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import decode_line, parse_channels

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import ServerProfile

# How the client notices a dead connection. When Wi-Fi drops, the connection does
# not close, it just goes silent, so the client has to check for itself.
POLL_SECONDS = 10  # wake up this often to check on the connection
PING_AFTER = 45  # after this many quiet seconds, ask the server "are you there?"
DEAD_AFTER = 90  # after this many quiet seconds, give up and reconnect
CLOSE_DELAY = 0.5  # seconds between shutting a connection and closing it, see hang_up


class ConnectionMixin:
    """Talking to the server."""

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

        self.start_login()  # asks about signing in, only if a password is saved
        self.send_raw("NICK " + self.nick)
        self.send_raw("USER apple 0 * :Apple")

        buffer = b""
        last_heard = time.time()
        pinged = False
        reason = "the server closed the connection"
        while self.running:
            try:
                data = self.sock.recv(4096)
            except (TimeoutError, ssl.SSLError) as error:
                if isinstance(error, ssl.SSLError) and "timed out" not in str(error):
                    reason = "secure connection error: " + str(error)
                    break
                # Nothing arrived for a few seconds. That is normal, unless it lasts.
                self.check_login_timeout()
                quiet = time.time() - last_heard
                if quiet > DEAD_AFTER:
                    reason = f"no reply from the server for {int(quiet)} seconds"
                    break
                if quiet > PING_AFTER and not pinged:
                    pinged = True
                    self.send_raw("PING :keepalive")
                continue
            except (OSError, AttributeError) as error:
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
                    self.handle_line(decode_line(line))

        try:
            with self.send_lock:
                if self.sock:
                    self.sock.close()
        except OSError:
            pass
        self.last_reason = reason
        self.log("Connection ended: " + reason + (" (was connected)" if self.registered else ""))
        if self.registered:
            self.last_joined = list(self.joined)
            self.last_channel = self.channel
        return self.registered
