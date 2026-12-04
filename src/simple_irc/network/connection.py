"""The network side: connecting, noticing a dead connection, reconnecting
automatically, and sending lines to the server."""

import socket
import ssl
import time

from simple_irc.protocol.irc_protocol import decode_line, parse_channels

# How the client notices a dead connection. When Wi-Fi drops, the connection does
# not close, it just goes silent, so the client has to check for itself.
POLL_SECONDS = 10    # wake up this often to check on the connection
PING_AFTER = 45      # after this many quiet seconds, ask the server "are you there?"
DEAD_AFTER = 90      # after this many quiet seconds, give up and reconnect


class ConnectionMixin:
    """Talking to the server."""

    def send_raw(self, line):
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

    def apply_connection_changes(self, old):
        """Make new server, nickname and channel settings take effect now."""
        new = self.settings
        sign_in_changed = (
            (old.get("account"), old.get("password")) != (new.get("account"), new.get("password"))
        )
        if old["server"] != new["server"] or old["port"] != new["port"]:
            self.request_reconnect("settings")   # connects again, using the new sign-in details
            return
        if not self.connected:
            if any(old[key] != new[key] for key in ("nick", "channels")):
                self.request_reconnect("settings")
            elif sign_in_changed:
                self.add_message("Sign-in details changed. They are used the next time this server connects.", speak=True)
            return
        if sign_in_changed:
            self.add_message("Sign-in details changed. They are used the next time this server connects.", speak=True)
        if old["nick"] != new["nick"]:
            self.send_raw("NICK " + new["nick"])
        old_channels = parse_channels(old["channels"])
        new_channels = parse_channels(new["channels"])
        old_lower = [c.lower() for c in old_channels]
        new_lower = [c.lower() for c in new_channels]
        for channel in new_channels:
            if channel.lower() not in old_lower:
                self.send_raw("JOIN " + channel)
        for channel in old_channels:
            if channel.lower() not in new_lower:
                if channel.lower() in [c.lower() for c in self.joined]:
                    self.send_raw("PART " + channel)

    def request_reconnect(self, reason):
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
            with self.send_lock:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    connection.close()
                except OSError:
                    pass
        self.wake.set()

    def network_loop(self):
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
                    "Disconnected from the server. Reconnecting in %d seconds." % delay,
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
                    "Could not reach the server. Trying again in %d seconds." % delay,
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

    def run_connection(self):
        """One connection from start to finish.
        Returns True if the server welcomed us before the connection ended."""
        if self.fresh_start:
            # First connection, or new settings: use the saved nickname and channels.
            self.nick = self.settings["nick"]
            channels = parse_channels(self.settings["channels"])
            wanted = None
            self.last_joined = []
            self.last_channel = None
        else:
            # Reconnecting after a drop: go back to the same channels, and
            # make the channel you were typing to the current one again.
            # This remembers across failed attempts too, not just one drop.
            channels = list(self.last_joined) or parse_channels(self.settings["channels"])
            wanted = self.last_channel
        self.fresh_start = False
        self.rejoin = channels
        self.joined = []
        self.channel = None
        self.pending_switch = wanted.lower() if wanted else None
        self.connected = False
        self.registered = False

        if self.attempts > 0:
            self.add_message("Connecting to " + self.settings["server"] + "...")
        self.attempts += 1
        self.log("Connecting to %s port %s as %s" % (
            self.settings["server"], self.settings["port"], self.nick))

        try:
            context = ssl.create_default_context()
            raw = socket.create_connection(
                (self.settings["server"], self.settings["port"]), timeout=30
            )
            connection = context.wrap_socket(raw, server_hostname=self.settings["server"])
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
            except (socket.timeout, ssl.SSLError) as error:
                if isinstance(error, ssl.SSLError) and "timed out" not in str(error):
                    reason = "secure connection error: " + str(error)
                    break
                # Nothing arrived for a few seconds. That is normal, unless it lasts.
                self.check_login_timeout()
                quiet = time.time() - last_heard
                if quiet > DEAD_AFTER:
                    reason = "no reply from the server for %d seconds" % int(quiet)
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
