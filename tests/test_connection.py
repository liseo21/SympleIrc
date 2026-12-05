"""The network side, end to end, against a fake IRC server on this computer
(server_connection.py, event_loop.py).

The real program always uses a secure connection. Here the secure layer is
swapped for a plain one, so no certificates are needed; everything else is
the real code talking over a real socket."""

import asyncio
import contextlib
import queue
import socket
import threading
import time
import unittest
from dataclasses import replace
from unittest import mock

from support import FakeFrame, make_profile

from simple_irc.network.server_connection import LINE_LIMIT, ServerConnection

WAIT = 5.0  # longest any test waits for something to happen
MODULE = "simple_irc.network.server_connection"


async def open_plain(host, port, certificate="", through=""):
    """Stands in for open_stream: the same, without the secure layer."""
    return await asyncio.open_connection(host, port, limit=LINE_LIMIT)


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
        # A plain connection, and a short wait for the server to hang up after
        # QUIT (the fake server never does by itself), to keep the tests quick.
        # The flood guard's gap is short too, so tests that send many lines stay quick.
        patcher = mock.patch.multiple(MODULE, open_stream=open_plain, GOODBYE_WAIT=0.3, SEND_GAP=0.01)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        self.frame = FakeFrame()

    def start(self, **profile_changes):
        profile = make_profile(server="127.0.0.1", port=self.server.port, **profile_changes)
        conn = ServerConnection(self.frame, profile)
        self.frame.connections.append(conn)
        self.addCleanup(conn.stop)
        conn.start()
        return conn

    def connect(self, **profile_changes):
        conn = self.start(**profile_changes)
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

    def test_a_line_too_long_is_skipped(self):
        conn, client = self.connect()
        client.welcome()
        client.send(":bob!u@h PRIVMSG #x :" + "a" * 70_000)  # more than LINE_LIMIT
        client.send(":bob!u@h PRIVMSG #x :after")
        self.wait_for_text("bob: after")
        self.assertTrue(conn.connected)

    def test_text_that_cannot_be_sent_as_is_is_still_sent(self):
        # Half of a character (from a broken paste or a script) cannot be
        # written as UTF-8. It becomes ? instead of the line being lost.
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")  # so connected below means it stayed connected
        conn.send_raw("PRIVMSG #x :raw \ud800 line")
        self.assertEqual(client.expect("PRIVMSG"), "PRIVMSG #x :raw ? line")
        conn.send_chat("#x", "chat \udfff line")
        self.assertEqual(client.expect("PRIVMSG"), "PRIVMSG #x :chat ? line")
        self.assertTrue(conn.connected)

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

    def test_typing_from_another_thread_is_sent_in_order(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        for number in range(20):
            conn.send_raw(f"PRIVMSG #x :{number}")
        for number in range(20):
            self.assertEqual(client.expect("PRIVMSG"), f"PRIVMSG #x :{number}")

    def test_refused_by_the_server_says_why(self):
        conn, client = self.connect()
        client.expect("USER ")
        client.send("ERROR :Closing Link: 127.0.0.1 (K-Lined)")
        client.close()
        self.wait_for_text(
            "The server closed the connection: Closing Link: 127.0.0.1 (K-Lined). Trying again in 5 seconds."
        )
        self.assertNotIn("Could not reach the server.", " ".join(self.frame.texts()))

    def test_hung_up_before_signing_in(self):
        conn, client = self.connect()
        client.expect("USER ")
        client.close()
        self.wait_for_text(
            "The server closed the connection before you were signed in. Trying again in 5 seconds."
        )

    def test_could_not_connect(self):
        self.server.close()  # nothing is listening any more
        conn = self.start()
        self.wait_for_text("Could not reach the server. Trying again in 5 seconds.")
        self.assertFalse(conn.connected)
        self.assertTrue(any(t.startswith("Could not connect: ") for t in self.frame.texts()))


class FloodGuardTests(ConnectionTestCase):
    """A few lines go straight away; after that they are paced, in order."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.multiple(MODULE, SEND_BURST=3, SEND_GAP=0.15)
        patcher.start()
        self.addCleanup(patcher.stop)

    def welcomed(self):
        conn, client = self.connect(channels="")
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        time.sleep(0.5)  # let the guard fill up again after signing in
        return conn, client

    def test_a_big_paste_is_paced_and_kept_in_order(self):
        conn, client = self.welcomed()
        started = time.monotonic()
        for number in range(10):
            conn.send_raw(f"PRIVMSG #x :{number}")
        for number in range(10):
            self.assertEqual(client.expect("PRIVMSG"), f"PRIVMSG #x :{number}")
        # 3 straight away, then 7 more at 0.15 seconds each.
        self.assertGreater(time.monotonic() - started, 0.9)
        self.wait_for_text("All the waiting lines are sent.")
        told = [t for t in self.frame.texts() if t.startswith("Sending slowly")]
        self.assertEqual(told, ["Sending slowly so the server does not cut you off. 5 lines are waiting."])

    def test_a_few_lines_are_not_held_back(self):
        conn, client = self.welcomed()
        started = time.monotonic()
        for number in range(3):
            conn.send_raw(f"PRIVMSG #x :{number}")
        for number in range(3):
            client.expect(f"PRIVMSG #x :{number}")
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertFalse(any(t.startswith("Sending slowly") for t in self.frame.texts()))

    def test_a_runaway_script_cannot_queue_forever(self):
        conn, client = self.welcomed()
        with mock.patch(f"{MODULE}.MAX_WAITING", 4):
            for number in range(20):
                conn.send_raw(f"PRIVMSG #x :{number}")
            wait_until(lambda: any(t.startswith("Too many lines") for t in self.frame.texts()), "too many")
            # 3 straight away and 4 waiting are sent; the rest are not.
            for number in range(7):
                self.assertEqual(client.expect("PRIVMSG"), f"PRIVMSG #x :{number}")
            wait_until(lambda: not conn.pacer.waiting, "the waiting lines sent")
            time.sleep(0.3)  # time for any line that should not be sent to show up
        extra = []
        while not client.lines.empty():
            extra.append(client.lines.get())
        self.assertEqual([line for line in extra if line and line.startswith("PRIVMSG")], [])
        self.assertEqual(len([t for t in self.frame.texts() if t.startswith("Too many lines")]), 1)

    def test_answering_the_server_jumps_the_queue(self):
        conn, client = self.welcomed()
        for number in range(10):
            conn.send_raw(f"PRIVMSG #x :{number}")
        client.send("PING :are-you-there")
        client.expect("PONG :are-you-there")
        self.assertLess(len([s for s in client.seen if s.startswith("PRIVMSG")]), 10)

    def test_lines_still_waiting_at_goodbye_are_reported(self):
        conn, client = self.welcomed()
        for number in range(10):
            conn.send_raw(f"PRIVMSG #x :{number}")
        conn.stop()
        client.expect("QUIT")
        self.assertTrue(any(t.startswith("Sending slowly") for t in self.frame.texts()))
        wait_until(lambda: any("still waiting" in t for t in self.frame.texts()), "the lines not sent")
        waiting = [t for t in self.frame.texts() if "still waiting and not sent" in t]
        self.assertEqual(len(waiting), 1)
        self.assertRegex(waiting[0], r"^\d+ lines were still waiting and not sent\.$")


class GoodbyeTests(ConnectionTestCase):
    """How the program ends a connection. Closing too soon loses the QUIT on Windows."""

    def test_stop_says_goodbye(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        task = conn.stop()
        client.expect("QUIT :Goodbye")
        client.expect_hangup()
        assert task is not None
        task.result(WAIT)  # the network task ends once the goodbye is done
        self.assertFalse(conn.connected)
        self.assertFalse(conn.running)

    def test_goodbye_arrives_while_the_server_is_still_talking(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        for number in range(300):
            client.send(f":bob!u@h PRIVMSG #x :line {number}")
        conn.stop()
        client.expect("QUIT :Goodbye")
        client.expect_hangup()

    def test_stop_finishes_as_soon_as_the_server_hangs_up(self):
        with mock.patch(f"{MODULE}.GOODBYE_WAIT", 30):
            conn, client = self.connect()
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            task = conn.stop()
            client.expect("QUIT :Goodbye")
            client.close()  # what a real server does after QUIT
            assert task is not None
            task.result(2)  # well before GOODBYE_WAIT

    def test_lines_after_goodbye_are_not_shown(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        conn.stop()
        client.expect("QUIT :Goodbye")
        client.send(":bob!u@h PRIVMSG #x :too late")
        client.expect_hangup()
        self.assertNotIn("bob: too late", self.frame.texts())

    def test_stop_while_connecting(self):
        started = threading.Event()

        async def never_gets_through(host, port, certificate="", through=""):
            started.set()
            await asyncio.sleep(60)

        with mock.patch(f"{MODULE}.open_stream", never_gets_through):
            conn = self.start()
            self.assertTrue(started.wait(WAIT))
            stopped = conn.stop()
            assert stopped is not None
            stopped.result(WAIT)
        self.assertFalse(any(t.startswith("Could not") for t in self.frame.texts()))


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
        conn.wake_up()  # skip the 5 second wait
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

    def test_thrown_out_after_signing_in_says_why(self):
        conn, client = self.connect()
        client.welcome()
        self.wait_for_text("Connected as Apple.")
        client.send("ERROR :Closing Link: 127.0.0.1 (Killed (oper (spamming)))")
        client.close()
        self.wait_for_text(
            "Disconnected. The server said: Closing Link: 127.0.0.1 (Killed (oper (spamming))). "
            "Reconnecting in 5 seconds."
        )
        line = next(m for m in self.frame.messages if m.text.startswith("Disconnected."))
        self.assertTrue(line.speak)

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

    def test_reconnect_while_still_connecting_is_not_lost(self):
        # Bug 4 in the audit: asking to reconnect (for example by saving new
        # settings) while the program was still reaching the server did nothing
        # until that connection later dropped, so the old settings stayed in use.
        attempts = []

        async def first_attempt_hangs(host, port, certificate="", through=""):
            attempts.append(port)
            if len(attempts) == 1:
                await asyncio.sleep(60)  # a server that never answers
            return await open_plain(host, port)

        with mock.patch(f"{MODULE}.open_stream", first_attempt_hangs):
            conn = self.start()
            wait_until(lambda: attempts, "the first attempt")
            conn.profile = replace(conn.profile, nick="Pear")
            conn.request_reconnect("settings")
            client = self.server.next_client()
            self.addCleanup(client.close)
            self.assertEqual(client.expect("NICK "), "NICK Pear")
        self.wait_for_text("Reconnecting with your new settings.")
        self.assertEqual(len(attempts), 2)

    def test_silent_server_is_noticed(self):
        with mock.patch.multiple(MODULE, POLL_SECONDS=0.1, PING_AFTER=0.3, DEAD_AFTER=0.8):
            conn, client = self.connect()
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            client.expect("PING :keepalive")  # asks "are you there?" ...
            self.wait_for_text("Disconnected from the server. Reconnecting in 5 seconds.")
        reason = [t for t in self.frame.texts() if t.startswith("Reason: ")]
        self.assertRegex(reason[0], r"^Reason: no reply from the server for \d+ seconds\.$")

    def test_quiet_but_healthy_server_is_kept(self):
        with mock.patch.multiple(MODULE, POLL_SECONDS=0.1, PING_AFTER=0.3, DEAD_AFTER=0.8):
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
        with self.assertLogs(MODULE, "ERROR") as logged:
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            client.send(":bob!u@h PRIVMSG #x :BOOM")
            client.send("PING :still-there")
            client.expect("PONG :still-there")
        self.assertIn("simulated bug", logged.output[0])
        # Since version 29 the log says what kind of line it was, not what it said.
        self.assertIn("Problem handling a PRIVMSG line", logged.output[0])
        self.assertNotIn("BOOM", logged.output[0])
        self.assertIn("A line from the server could not be handled, so it was skipped.", self.frame.texts())
        assert conn.task is not None
        self.assertFalse(conn.task.done())

    def test_a_mistake_in_the_network_task_is_reported(self):
        conn, client = self.connect()
        with (
            self.assertLogs(MODULE, "ERROR"),
            mock.patch.object(conn, "wait", side_effect=RuntimeError("oops")),
        ):
            client.welcome()
            self.wait_for_text("Connected as Apple.")
            client.close()  # after the drop, the program waits, and that goes wrong
            self.wait_for_text(
                "The connection stopped because of a problem in this program. Type /connect to try again."
            )
        self.assertFalse(conn.running)


if __name__ == "__main__":
    unittest.main()
