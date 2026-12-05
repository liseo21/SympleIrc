"""IRCv3 (version 42): asking the server what it can do (capabilities.py), and
using it: server times, ranks, away, address changes, your messages echoed back,
history, typing notices and read markers."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network import server_connection
from simple_irc.network.server_connection import server_time
from test_window import WindowTestCase, settle

T1 = "2026-12-05T10:00:00.000Z"
T2 = "2026-12-05T10:05:00.000Z"


def negotiated(conn, offered, acked=None):
    """Run the start of a connection: CAP LS, the server's list, and its yes."""
    conn.caps.start()
    conn.handle_line(f":srv CAP * LS :{offered}")
    requested = [line for line in conn.sent if line.startswith("CAP REQ :")]
    for line in requested:
        conn.handle_line(":srv CAP * ACK :" + (acked or line[len("CAP REQ :") :]))
    return conn


def connected(caps=("server-time", "message-tags", "batch"), channels=("#test",), **settings):
    """A welcomed connection, in channels, with these abilities switched on."""
    conn = make_connection(FakeFrame(**settings))
    registered(conn, channels)
    conn.caps.offered = dict.fromkeys(caps, "")
    conn.caps.enabled = set(caps)
    return conn


class NegotiationTests(unittest.TestCase):
    def test_asks_for_what_it_uses(self):
        conn = make_connection()
        conn.caps.start()
        self.assertEqual(conn.sent, ["CAP LS 302"])
        conn.handle_line(":srv CAP * LS :server-time multi-prefix echo-message account-tag draft/chathistory")
        self.assertEqual(conn.sent[-1], "CAP REQ :server-time multi-prefix draft/chathistory")
        conn.handle_line(":srv CAP * ACK :server-time multi-prefix draft/chathistory")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertEqual(conn.caps.enabled, {"server-time", "multi-prefix", "draft/chathistory"})

    def test_a_list_in_two_parts(self):
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(":srv CAP * LS * :server-time")
        self.assertEqual(conn.sent, ["CAP LS 302"])
        conn.handle_line(":srv CAP * LS :batch")
        self.assertEqual(conn.sent[-1], "CAP REQ :server-time batch")

    def test_nothing_wanted_ends_straight_away(self):
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(":srv CAP * LS :account-tag")
        self.assertEqual(conn.sent, ["CAP LS 302", "CAP END"])

    def test_choices_in_settings(self):
        conn = make_connection(FakeFrame(echo_messages=True, read_markers=True))
        conn.caps.start()
        conn.handle_line(":srv CAP * LS :echo-message draft/read-marker")
        self.assertEqual(conn.sent[-1], "CAP REQ :echo-message draft/read-marker")

    def test_refused_carries_on(self):
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(":srv CAP * LS :server-time")
        conn.handle_line(":srv CAP * NAK :server-time")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertEqual(conn.caps.enabled, set())

    def test_an_old_server(self):
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(":srv 421 Apple CAP :Unknown command")
        self.assertFalse(conn.caps.negotiating)
        self.assertEqual(conn.sent, ["CAP LS 302"], "no CAP END to a server that does not know CAP")

    def test_a_server_that_never_answers(self):
        conn = make_connection()
        conn.caps.start()
        with mock.patch("time.time", return_value=conn.caps.started + 21):
            conn.caps.check_timeout()
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_signing_in_alongside(self):
        conn = make_connection(password="pw")
        conn.caps.start()
        conn.handle_line(":srv CAP * LS :server-time sasl")
        self.assertEqual(conn.sent[-2:], ["CAP REQ :server-time", "CAP REQ :sasl"])
        conn.handle_line(":srv CAP * ACK :server-time")
        conn.handle_line(":srv CAP * ACK :sasl")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        conn.handle_line("AUTHENTICATE +")
        self.assertNotEqual(conn.sent[-1], "CAP END", "not before signing in is done")
        conn.handle_line(":srv 903 Apple :ok")
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_added_and_taken_away_while_connected(self):
        conn = connected(caps=())
        conn.handle_line(":srv CAP Apple NEW :away-notify account-tag")
        self.assertEqual(conn.sent[-1], "CAP REQ :away-notify")
        conn.handle_line(":srv CAP Apple ACK :away-notify")
        self.assertTrue(conn.caps.has("away-notify"))
        conn.handle_line(":srv CAP Apple DEL :away-notify")
        self.assertFalse(conn.caps.has("away-notify"))

    def test_changing_settings_while_connected(self):
        conn = connected(caps=())
        conn.caps.offered = {"echo-message": ""}
        conn.frame.settings = replace(conn.frame.settings, echo_messages=True)
        conn.caps.apply_settings()
        self.assertEqual(conn.sent[-1], "CAP REQ :echo-message")
        conn.handle_line(":srv CAP Apple ACK :echo-message")
        self.assertTrue(conn.echoing())
        conn.frame.settings = replace(conn.frame.settings, echo_messages=False)
        conn.caps.apply_settings()
        self.assertEqual(conn.sent[-1], "CAP REQ :-echo-message")
        conn.handle_line(":srv CAP Apple ACK :-echo-message")
        self.assertFalse(conn.caps.has("echo-message"))

    def test_caps_command(self):
        conn = connected(caps=("server-time", "batch"))
        conn.handle_command("caps", "")
        self.assertEqual(conn.frame.last().text, "IRCv3 abilities switched on: batch, server-time.")
        conn.caps.enabled = set()
        conn.handle_command("caps", "")
        self.assertIn("none the program uses", conn.frame.last().text)


class ServerTimeTests(unittest.TestCase):
    def test_reading_the_time(self):
        expected = datetime(2026, 12, 5, 10, 0, tzinfo=UTC).astimezone().replace(tzinfo=None)
        self.assertEqual(server_time(T1), expected)
        self.assertEqual(server_time("2026-12-05T10:00:00Z"), expected)
        for bad in ("", None, "yesterday", "2026-13-45T99:00:00Z"):
            self.assertIsNone(server_time(bad))

    def test_a_message_shows_when_it_was_sent(self):
        conn = connected()
        conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #test :hello")
        self.assertEqual(conn.frame.last().when, server_time(T1))
        conn.handle_line(":bob!u@h PRIVMSG #test :no time")
        self.assertIsNone(conn.frame.last().when, "now, when the server gives no time")

    def test_the_chat_log_uses_it(self):
        conn = connected(chat_logs=True)
        with mock.patch.object(server_connection.chat_logs, "write", return_value=None) as write:
            conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #test :hello")
        self.assertEqual(write.call_args.args[3], server_time(T1))


class PeopleTests(unittest.TestCase):
    def test_every_rank(self):
        conn = connected(caps=("multi-prefix",))
        conn.handle_line(":srv 353 Apple = #test :@+bob +carol")
        conn.handle_line(":srv 366 Apple #test :End")
        self.assertEqual(conn.members.names("#test"), ["@bob", "+carol"])
        conn.handle_line(":srv MODE #test -o bob")
        self.assertEqual(conn.members.names("#test"), ["+bob", "+carol"], "still voiced")

    def test_away(self):
        conn = connected(caps=("away-notify",))
        conn.handle_line(":srv 353 Apple = #test :bob carol")
        conn.handle_line(":srv 366 Apple #test :End")
        self.assertEqual(conn.sent[-1], "WHO #test", "who is away already")
        conn.handle_line(":srv 352 Apple #test u h srv bob G :0 Bob")
        conn.handle_line(":srv 352 Apple #test u h srv carol H :0 Carol")
        self.assertTrue(conn.members.is_away("bob"))
        self.assertFalse(conn.members.is_away("carol"))
        conn.handle_line(":carol!u@h AWAY :lunch")
        conn.handle_line(":bob!u@h AWAY")
        self.assertTrue(conn.members.is_away("Carol"))
        self.assertFalse(conn.members.is_away("bob"))
        conn.handle_line(":carol!u@h NICK carol_lunch")
        self.assertTrue(conn.members.is_away("carol_lunch"))
        self.assertEqual(conn.frame.texts()[-1], "carol is now known as carol_lunch.")

    def test_no_who_without_away_notify(self):
        conn = connected(caps=())
        conn.handle_line(":srv 366 Apple #test :End")
        self.assertNotIn("WHO #test", conn.sent)

    def test_an_address_change_is_quiet(self):
        conn = connected(caps=("chghost",))
        conn.handle_line(":bob!u@h CHGHOST newuser new.host")
        self.assertEqual(conn.frame.messages, [])


class EchoTests(unittest.TestCase):
    def setUp(self):
        self.conn = connected(caps=("echo-message",), echo_messages=True)
        self.conn.handle_line(":bob!u@h PRIVMSG Apple :hi")  # a conversation with bob is open
        self.conn.frame.messages.clear()
        self.conn.frame.script_events.clear()

    def test_nothing_shown_until_it_comes_back(self):
        conn = self.conn
        conn.handle_command("msg", "bob hello")
        self.assertEqual(conn.sent[-1], "PRIVMSG bob :hello")
        self.assertEqual(conn.frame.messages, [])
        conn.handle_line(":Apple!u@h PRIVMSG bob :hello")
        self.assertEqual(conn.frame.texts(), ["You to bob: hello"])
        self.assertFalse(conn.frame.last().speak, "your own messages are not spoken unless you chose that")

    def test_in_a_channel(self):
        conn = self.conn
        conn.handle_line(":Apple!u@h PRIVMSG #test :hello all")
        conn.handle_line(":Apple!u@h PRIVMSG #test :\x01ACTION waves\x01")
        conn.handle_line(":Apple!u@h NOTICE #test :a notice")
        self.assertEqual(conn.frame.texts(), ["You: hello all", "* Apple waves", "Notice to #test: a notice"])
        self.assertEqual(conn.frame.script_events, [], "your own messages run no scripts")

    def test_your_ctcp_is_never_answered(self):
        conn = self.conn
        conn.sent.clear()
        conn.handle_line(":Apple!u@h PRIVMSG bob :\x01VERSION\x01")
        conn.handle_line(":Apple!u@h NOTICE bob :\x01VERSION Simple IRC Client\x01")
        self.assertEqual(conn.sent, [])
        self.assertEqual(conn.frame.messages, [])

    def test_off_in_settings(self):
        conn = connected(caps=("echo-message",))
        conn.handle_command("msg", "bob hello")
        self.assertEqual(conn.frame.texts(), ["You to bob: hello"], "shown straight away, as before")


class HistoryTests(unittest.TestCase):
    def history_conn(self, **settings):
        return connected(caps=("server-time", "batch", "draft/chathistory"), **settings)

    def test_asked_for_on_joining(self):
        conn = self.history_conn(chat_history=True)
        conn.handle_line(":Apple!u@h JOIN #more")
        self.assertEqual(conn.sent[-1], "CHATHISTORY LATEST #more * 50")

    def test_not_asked_for_unless_chosen(self):
        conn = self.history_conn()
        conn.handle_line(":Apple!u@h JOIN #more")
        self.assertFalse(any(line.startswith("CHATHISTORY") for line in conn.sent))

    def test_replayed_quietly(self):
        conn = self.history_conn(chat_logs=True)
        conn.sent.clear()
        with mock.patch.object(server_connection.chat_logs, "write", return_value=None) as write:
            for line in (
                ":srv BATCH +h1 chathistory #test",
                f"@batch=h1;time={T1} :bob!u@h PRIVMSG #test :Apple, old news",
                f"@batch=h1;time={T1} :bob!u@h PRIVMSG #test :\x01VERSION\x01",
                f"@batch=h1;time={T2} :Apple!u@h PRIVMSG #test :my old line",
                ":srv BATCH -h1",
            ):
                conn.handle_line(line)
        old = conn.frame.messages[:-1]
        self.assertEqual([m.text for m in old], ["bob: Apple, old news", "You: my old line"])
        self.assertTrue(all(not m.speak and m.sound is None and not m.mention for m in old))
        self.assertEqual(old[0].when, server_time(T1))
        self.assertEqual(conn.frame.last().text, "3 earlier messages from the history of #test.")
        self.assertTrue(conn.frame.last().speak)
        self.assertEqual(conn.sent, [], "an old CTCP request is not answered")
        self.assertEqual(conn.frame.script_events, [])
        self.assertEqual(conn.unread, {})
        write.assert_not_called()
        conn.handle_line(f"@time={T2} :bob!u@h PRIVMSG #test :new")
        self.assertTrue(conn.frame.last().speak, "after the history, messages are spoken again")

    def test_asking_again_only_for_what_is_newer(self):
        conn = self.history_conn(chat_history=True)
        conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #test :hi")
        conn.handle_line(":Apple!u@h JOIN #test")
        self.assertEqual(conn.sent[-1], f"CHATHISTORY LATEST #test timestamp={T1} 50")

    def test_empty_history(self):
        conn = self.history_conn()
        conn.handle_line(":srv BATCH +h2 chathistory #test")
        conn.handle_line(":srv BATCH -h2")
        self.assertEqual(conn.frame.last().text, "No earlier messages in #test.")

    def test_history_command(self):
        conn = self.history_conn()
        conn.handle_line(":srv 005 Apple CHATHISTORY=20 :are supported")
        conn.handle_command("history", "")
        self.assertEqual(conn.sent[-1], "CHATHISTORY LATEST #test * 20", "no more than the server gives")
        conn.handle_command("history", "5")
        self.assertEqual(conn.sent[-1], "CHATHISTORY LATEST #test * 5")
        conn.handle_command("history", "lots")
        self.assertIn("Usage", conn.frame.last().text)

    def test_a_server_without_history(self):
        conn = connected(caps=())
        conn.handle_command("history", "")
        self.assertEqual(
            conn.frame.last().text, "This server does not keep history for the program to ask for."
        )


class TypingTests(unittest.TestCase):
    def test_hearing_someone_type(self):
        conn = connected(hear_typing=True)
        with mock.patch("time.monotonic", return_value=100.0):
            conn.handle_line("@+typing=active :bob!u@h TAGMSG Apple")
        self.assertEqual(conn.frame.texts(), ["bob is typing to you."])
        self.assertTrue(conn.frame.last().speak)
        with mock.patch("time.monotonic", return_value=103.0):
            conn.handle_line("@+typing=active :bob!u@h TAGMSG Apple")
        self.assertEqual(len(conn.frame.messages), 1, "said once while they keep typing")
        conn.handle_line("@+typing=done :bob!u@h TAGMSG Apple")
        with mock.patch("time.monotonic", return_value=104.0):
            conn.handle_line("@+draft/typing=active :bob!u@h TAGMSG Apple")
        self.assertEqual(len(conn.frame.messages), 2, "said again when they start again")

    def test_quiet_unless_chosen_and_private(self):
        conn = connected()
        conn.handle_line("@+typing=active :bob!u@h TAGMSG Apple")
        conn = connected(hear_typing=True)
        conn.handle_line("@+typing=active :bob!u@h TAGMSG #test")
        conn.handle_line("@+typing=active :eve!u@h TAGMSG Apple")
        conn.frame.settings = replace(conn.frame.settings, ignored=("eve",))
        conn.handle_line("@+typing=active :eve!u@h TAGMSG Apple")
        self.assertEqual(conn.frame.texts(), ["eve is typing to you."], "not in a channel, nor once ignored")

    def test_letting_people_see(self):
        conn = connected(share_typing=True)
        with mock.patch("time.time", return_value=100.0):
            conn.send_typing("bob", "active")
            conn.send_typing("bob", "active")
        self.assertEqual(conn.sent, ["@+typing=active TAGMSG bob"], "at most every 3 seconds")
        with mock.patch("time.time", return_value=104.0):
            conn.send_typing("bob", "active")
        conn.send_typing("bob", "done")
        conn.send_typing("bob", "done")
        self.assertEqual(conn.sent[1:], ["@+typing=active TAGMSG bob", "@+typing=done TAGMSG bob"])
        conn.send_typing("bob", "active")
        conn.send_typing("bob", "sent")
        self.assertEqual(conn.sent[-1], "@+typing=active TAGMSG bob", "the message itself says you stopped")

    def test_nothing_shared_unless_chosen(self):
        conn = connected()
        conn.send_typing("bob", "active")
        self.assertEqual(conn.sent, [], "not switched on in settings")
        conn = connected(caps=(), share_typing=True)
        conn.send_typing("bob", "active")
        self.assertEqual(conn.sent, [])


class ReadMarkerTests(unittest.TestCase):
    def marker_conn(self, **settings):
        conn = connected(caps=("server-time", "draft/read-marker"), channels=("#test", "#other"), **settings)
        conn.frame.active = conn
        conn.switch_to("#test")
        conn.sent.clear()
        return conn

    def test_going_somewhere_marks_it_read(self):
        conn = self.marker_conn(read_markers=True)
        conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #other :hi")
        self.assertIn("#other", conn.unread)
        conn.switch_to("#other")
        self.assertEqual(conn.sent, [f"MARKREAD #other timestamp={T1}"])
        conn.switch_to("#test")
        conn.switch_to("#other")
        self.assertEqual(len(conn.sent), 1, "nothing new to mark")

    def test_messages_where_you_are(self):
        conn = self.marker_conn(read_markers=True)
        with mock.patch("time.time", return_value=1000.0):
            conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #test :one")
        with mock.patch("time.time", return_value=1010.0):
            conn.handle_line(f"@time={T2} :bob!u@h PRIVMSG #test :two")
        self.assertEqual(conn.sent, [f"MARKREAD #test timestamp={T1}"], "at most every 30 seconds")

    def test_read_on_another_device(self):
        conn = self.marker_conn(read_markers=True)
        conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #other :hi")
        conn.handle_line(f":srv MARKREAD #other timestamp={T2}")
        self.assertNotIn("#other", conn.unread)

    def test_off_unless_chosen(self):
        conn = self.marker_conn()
        conn.handle_line(f"@time={T1} :bob!u@h PRIVMSG #other :hi")
        conn.switch_to("#other")
        self.assertEqual(conn.sent, [])


class TypingBoxTests(WindowTestCase):
    settings_changes = {"share_typing": True}

    def test_the_typing_box_lets_people_see(self):
        conn = self.sign_in()
        conn.caps.enabled = {"message-tags"}
        conn.sent.clear()
        box = self.frame.input_box
        box.SetValue("hel")
        self.assertEqual(conn.sent, ["@+typing=active TAGMSG #test"])
        box.SetValue("")
        self.assertEqual(conn.sent[-1], "@+typing=done TAGMSG #test")
        box.SetValue("/join #x")
        self.assertEqual(len(conn.sent), 2, "commands are not typing to anyone")
        conn.typing_sent.clear()
        box.SetValue("hello")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.assertEqual(conn.sent[-1], "PRIVMSG #test :hello", "no 'done' after sending")


if __name__ == "__main__":
    unittest.main()
