"""The network side, end to end, against a fake IRC server on this computer
(server_connection.py).

The real program always uses a secure connection. Here the secure layer is
swapped for a plain one, so no certificates are needed; everything else is
the real code talking over a real socket."""

import contextlib
import queue
import socket
import threading
import time
import unittest
from unittest import mock

from support import FakeFrame, make_profile

from simple_irc.network.server_connection import ServerConnection

WAIT = 5.0  # longest any test waits for something to happen


class PlainContext:
    """Stands in for the SSL context: hands the plain socket straight back."""

    def wrap_socket(self, raw, server_hostname=None):
        return raw


class FakeClient:
    """The fake server's side of one connection from the program."""

    def __init__(self, sock):
        self.sock = sock
        self.lines = queue.Queue()
        self.seen = []
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buffer = b""
        try:
            while True:
                data = self.sock.recv(4096)
                if not data:
                    break
                buffer += data
                while b"\r\n" in buffer:
                    line, buffer = buffer.split(b"\r\n", 1)
                    self.lines.put(line.decode("utf-8"))
        except OSError:
            pass
        self.lines.put(None)  # the program hung up

    def send(self, line):
        self.sock.sendall((line + "\r\n").encode("utf-8"))

    def expect(self, wanted):
        """Wait for a line starting with wanted. Returns it."""
        deadline = time.time() + WAIT
        while time.time() < deadline:
            try:
                line = self.lines.get(timeout=deadline - time.time())
            except queue.Empty:
                break
            if line is None:
                raise AssertionError(f"the program hung up while waiting for {wanted!r}; saw {self.seen!r}")
            self.seen.append(line)
            if line.startswith(wanted):
                return line
        raise AssertionError(f"never received {wanted!r}; saw {self.seen!r}")

    def expect_hangup(self):
        deadline = time.time() + WAIT
        while time.time() < deadline:
            try:
                line = self.lines.get(timeout=deadline - time.time())
            except queue.Empty:
                break
            if line is None:
                return
            self.seen.append(line)
        raise AssertionError("the program did not hang up")

    def welcome(self, nick="Apple"):
        self.expect("NICK ")
        self.expect("USER ")
        self.send(f":irc.test 001 {nick} :Welcome")

    def close(self):
        with contextlib.suppress(OSError):
            self.sock.close()


class FakeServer:
    def __init__(self):
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen()
        self.port = self.listener.getsockname()[1]
        self.clients = queue.Queue()
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        try:
            while True:
                sock, _ = self.listener.accept()
                self.clients.put(FakeClient(sock))
        except OSError:
            pass

    def next_client(self):
        try:
            return self.clients.get(timeout=WAIT)
        except queue.Empty:
            raise AssertionError("the program never connected") from None

    def close(self):
        self.listener.close()


def wait_until(condition, what):
    deadline = time.time() + WAIT
    while time.time() < deadline:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("timed out waiting for: " + what)


class ConnectionTestCase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch(
            "simple_irc.network.server_connection.ssl.create_default_context", return_value=PlainContext()
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        self.frame = FakeFrame()

    def connect(self, **profile_changes):
        profile = make_profile(server="127.0.0.1", port=self.server.port, **profile_changes)
        conn = ServerConnection(self.frame, profile)
        self.frame.connections.append(conn)
        self.addCleanup(conn.stop)
        conn.start()
        client = self.server.next_client()
        self.addCleanup(client.close)
        return conn, client

    def wait_for_text(self, text):
        wait_until(lambda: text in self.frame.texts(), repr(text))


class ConnectTests(ConnectionTestCase):
    def test_register_and_join(self):
        conn, client = self.connect(channels="#a, #b")
        self.assertEqual(client.expect("NICK "), "NICK Apple")
        self.assertEqual(client.expect("USER "), "USER apple 0 * :Apple")
        client.send(":irc.test 001 Apple :Welcome")
        client.expect("JOIN #a")
        client.expect("JOIN #b")
        client.send(":Apple!u@h JOIN #a")
        wait_until(lambda: conn.channel == "#a", "joined #a")
        self.assertTrue(conn.connected)
        self.assertIn("Connecting to 127.0.0.1...", self.frame.texts())
        self.assertIn("Connected as Apple.", self.frame.texts())

    def test_ping_pong(self):
        conn, client = self.connect()
        client.welcome()
        client.send("PING :abc")
        client.expect("PONG :abc")

    def test_lines_split_across_packets(self):
        conn, client = self.connect()
        client.welcome()
        text = ":bob!u@h PRIVMSG #x :café 👍\r\n".encode()
        split = text.index("é".encode()) + 1  # in the middle of é
        client.sock.sendall(text[:split])
        time.sleep(0.1)
        client.sock.sendall(text[split:])
        self.wait_for_text("bob: café 👍")

    def test_sign_in_before_registration(self):
        conn, client = self.connect(password="pw")
        client.expect("CAP LS 302")
        client.send(":irc.test CAP * LS :sasl")
        client.expect("CAP REQ :sasl")
        client.send(":irc.test CAP * ACK :sasl")
        client.expect("AUTHENTICATE PLAIN")
        client.send("AUTHENTICATE +")
        client.expect("AUTHENTICATE ")
        client.send(":irc.test 903 Apple :SASL authentication successful")
        client.expect("CAP END")
        self.wait_for_text("Signed in as Apple.")

    def test_stop_says_goodbye(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        conn.stop()
        client.expect("QUIT :Goodbye")
        client.expect_hangup()
        wait_until(lambda: not conn.thread.is_alive(), "network thread to end")
        self.assertFalse(conn.connected)

    def test_could_not_connect(self):
        self.server.close()  # nothing is listening any more
        profile = make_profile(server="127.0.0.1", port=self.server.port)
        conn = ServerConnection(self.frame, profile)
        self.frame.connections.append(conn)
        self.addCleanup(conn.stop)
        conn.start()
        self.wait_for_text("Could not reach the server. Trying again in 5 seconds.")
        self.assertFalse(conn.connected)


class FakeSocket:
    """Records what is done to a connection, and what the program looked like at the time."""

    def __init__(self, conn):
        self.conn = conn
        self.calls = []

    def sendall(self, data):
        self.calls.append(("send", data.decode(), self.conn.running))

    def shutdown(self, how):
        self.calls.append(("shutdown", how, self.conn.running))

    def close(self):
        self.calls.append(("close", None, self.conn.running))


class HangUpTests(unittest.TestCase):
    """How the program ends a connection. Getting the order wrong loses the QUIT
    on Windows, but only now and then, so these check the order itself."""

    def make(self):
        conn = ServerConnection(FakeFrame(), make_profile())
        conn.running = True
        conn.sock = FakeSocket(conn)
        return conn, conn.sock

    def test_stop_says_goodbye_before_marking_itself_stopped(self):
        conn, sock = self.make()
        with mock.patch("simple_irc.network.server_connection.threading.Timer") as timer:
            conn.stop()
        self.assertEqual(sock.calls[0], ("send", "QUIT :Goodbye\r\n", True))
        self.assertEqual(sock.calls[1], ("shutdown", socket.SHUT_WR, True))
        self.assertEqual(len(sock.calls), 2)  # not closed straight away...
        self.assertFalse(conn.running)
        delay, close, args = timer.call_args[0]
        self.assertEqual(delay, 0.5)  # ...but a moment later
        close(*args)
        self.assertEqual(sock.calls[2][0], "close")

    def test_reconnect_says_goodbye_the_same_way(self):
        conn, sock = self.make()
        with mock.patch("simple_irc.network.server_connection.threading.Timer"):
            conn.request_reconnect("manual")
        self.assertEqual(
            [c[:2] for c in sock.calls],
            [
                ("send", "QUIT :Reconnecting\r\n"),
                ("shutdown", socket.SHUT_WR),
            ],
        )


class ReconnectTests(ConnectionTestCase):
    def test_reconnects_and_rejoins_after_a_drop(self):
        conn, client = self.connect(channels="#a")
        client.welcome()
        client.expect("JOIN #a")
        client.send(":Apple!u@h JOIN #a")
        client.send(":Apple!u@h JOIN #b")
        client.send(":Apple!u@h NICK Pear")
        wait_until(lambda: conn.joined == ["#a", "#b"] and conn.nick == "Pear", "joined both")
        conn.handle_command("channel", "#b")
        client.close()  # the server hangs up
        self.wait_for_text("Disconnected from the server. Reconnecting in 5 seconds.")
        # The exact reason depends on how the hang-up arrives (on Windows it
        # is often "network error: ... forcibly closed"), so only check it is given.
        self.assertTrue(any(t.startswith("Reason: ") for t in self.frame.texts()))
        conn.wake.set()  # skip the 5 second wait
        again = self.server.next_client()
        self.addCleanup(again.close)
        # A reconnect keeps the nickname you had when it dropped...
        self.assertEqual(again.expect("NICK "), "NICK Pear")
        again.expect("USER ")
        again.send(":irc.test 001 Pear :Welcome")
        # ...and goes back to the channels you were in, and the one you were typing to.
        again.expect("JOIN #a")
        again.expect("JOIN #b")
        again.send(":Pear!u@h JOIN #a")
        again.send(":Pear!u@h JOIN #b")
        wait_until(lambda: conn.channel == "#b", "back in #b")

    def test_manual_reconnect(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        conn.handle_command("reconnect", "")
        client.expect("QUIT :Reconnecting")
        again = self.server.next_client()
        self.addCleanup(again.close)
        again.expect("NICK Apple")
        self.wait_for_text("Reconnecting.")

    def test_silent_server_is_noticed(self):
        with mock.patch.multiple(
            "simple_irc.network.server_connection", POLL_SECONDS=0.1, PING_AFTER=0.3, DEAD_AFTER=0.8
        ):
            conn, client = self.connect()
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            client.expect("PING :keepalive")  # asks "are you there?" ...
            self.wait_for_text("Disconnected from the server. Reconnecting in 5 seconds.")
        reason = [t for t in self.frame.texts() if t.startswith("Reason: ")]
        self.assertRegex(reason[0], r"^Reason: no reply from the server for \d+ seconds\.$")

    def test_quiet_but_healthy_server_is_kept(self):
        with mock.patch.multiple(
            "simple_irc.network.server_connection", POLL_SECONDS=0.1, PING_AFTER=0.3, DEAD_AFTER=0.8
        ):
            conn, client = self.connect()
            client.welcome()
            for _ in range(3):
                client.expect("PING :keepalive")
                client.send(":irc.test PONG irc.test :keepalive")
            self.assertTrue(conn.connected)

    def test_an_error_handling_one_line_does_not_end_the_connection(self):
        # Bug 1 in the audit: any unexpected error while handling a line ended
        # the network thread, silently and for good. Now the line is skipped.
        conn, client = self.connect()
        real = conn.handle_line

        def handle(line):
            if "BOOM" in line:
                raise RuntimeError("simulated bug")
            real(line)

        conn.handle_line = handle
        with self.assertLogs("simple_irc.network.server_connection", "ERROR") as logged:
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            client.send(":bob!u@h PRIVMSG #x :BOOM")
            client.send("PING :still-there")
            client.expect("PONG :still-there")
        self.assertIn("simulated bug", logged.output[0])
        self.assertIn("BOOM", logged.output[0])
        self.assertIn("A line from the server could not be handled, so it was skipped.", self.frame.texts())
        self.assertTrue(conn.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
