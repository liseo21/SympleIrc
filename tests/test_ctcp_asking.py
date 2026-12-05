"""Asking people things with CTCP (release 1.1): /ctcp, /version, /ping and /time,
and their answers said in plain words. Answering is tested in test_events.py."""

import unittest
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network import ctcp
from simple_irc.scripting.mirc_common import ScriptError
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_scripts import EngineTestCase


def connected():
    conn = make_connection(FakeFrame())
    return registered(conn)


class AskingTests(unittest.TestCase):
    def test_version_is_asked_and_the_answer_said(self):
        conn = connected()
        conn.commands.handle("version", "bob")
        self.assertEqual(conn.sent, ["PRIVMSG bob :\x01VERSION\x01"])
        self.assertEqual(conn.frame.texts(), ["Asked bob for their client version."])
        conn.handle_line(":Bob!u@h NOTICE Apple :\x01VERSION mIRC 7.7\x01")
        self.assertEqual(conn.frame.last().text, "Bob uses mIRC 7.7.")
        self.assertTrue(conn.frame.last().speak)

    def test_ping_says_how_long(self):
        conn = connected()
        with mock.patch("time.time", return_value=1000.0):
            conn.commands.handle("ping", "bob")
        self.assertEqual(conn.sent, ["PRIVMSG bob :\x01PING 1000.000\x01"])
        self.assertEqual(conn.frame.last().text, "Pinged bob.")
        with mock.patch("time.time", return_value=1000.42):
            conn.handle_line(":bob!u@h NOTICE Apple :\x01PING 1000.000\x01")
        self.assertEqual(conn.frame.last().text, "bob answered your ping in 0.42 seconds.")

    def test_odd_ping_answer(self):
        conn = connected()
        conn.commands.handle("ping", "bob")
        conn.handle_line(":bob!u@h NOTICE Apple :\x01PING nonsense\x01")
        self.assertEqual(conn.frame.last().text, "bob answered your ping.")

    def test_time_and_anything_else(self):
        conn = connected()
        conn.commands.handle("time", "bob")
        conn.handle_line(":bob!u@h NOTICE Apple :\x01TIME Sat Dec 05 20:00:00 2026\x01")
        self.assertEqual(conn.frame.last().text, "bob's time: Sat Dec 05 20:00:00 2026.")
        conn.commands.handle("ctcp", "bob clientinfo")
        self.assertEqual(conn.sent[-1], "PRIVMSG bob :\x01CLIENTINFO\x01")
        conn.handle_line(":bob!u@h NOTICE Apple :\x01CLIENTINFO VERSION PING\x01")
        self.assertEqual(conn.frame.last().text, "bob answered CLIENTINFO: VERSION PING")
        conn.commands.handle("ctcp", "bob finger please")
        self.assertEqual(conn.sent[-1], "PRIVMSG bob :\x01FINGER please\x01")

    def test_answers_not_asked_for_stay_quiet(self):
        conn = connected()
        conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION mIRC 7\x01")
        self.assertEqual(conn.frame.last().text, "Reply from bob: VERSION mIRC 7")
        self.assertFalse(conn.frame.last().speak)
        conn.commands.handle("version", "bob")
        conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION one\x01")
        conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION two\x01")
        self.assertEqual(conn.frame.last().text, "Reply from bob: VERSION two", "one answer per question")

    def test_late_answers_are_not_said(self):
        conn = connected()
        with mock.patch("time.time", return_value=1000.0):
            conn.commands.handle("version", "bob")
        with mock.patch("time.time", return_value=1000.0 + ctcp.ANSWER_WAIT + 1):
            conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION late\x01")
        self.assertFalse(conn.frame.last().speak)

    def test_no_name_asks_who_you_talk_to(self):
        conn = connected()
        conn.commands.handle("version", "")
        self.assertEqual(conn.sent, [], "in a channel, a name is needed")
        self.assertEqual(conn.frame.last().text, "Usage: /version name")
        conn.channel = "carol"
        conn.commands.handle("version", "")
        self.assertEqual(conn.sent, ["PRIVMSG carol :\x01VERSION\x01"])

    def test_refused_requests(self):
        conn = connected()
        for argument, said in (
            ("bob dcc send x", "not supported"),
            ("bob action waves", "/me"),
            ("bob ver-sion", "one word of letters"),
            ("bob", "Usage: /ctcp"),
        ):
            with self.subTest(argument):
                conn.commands.handle("ctcp", argument)
                self.assertIn(said, conn.frame.last().text)
        self.assertEqual(conn.sent, [])

    def test_nothing_hidden_rides_along(self):
        conn = connected()
        conn.commands.handle("ctcp", "bob finger a\x01b")
        self.assertEqual(conn.sent, ["PRIVMSG bob :\x01FINGER ab\x01"])

    def test_not_connected(self):
        conn = make_connection(FakeFrame())
        conn.commands.handle("version", "bob")
        self.assertEqual(conn.sent, [])
        self.assertEqual(conn.frame.last().text, "Not connected right now.")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+V"], "/version ...")
        self.assertEqual(keys["Ctrl+Shift+H"], "/ping ...")


class ScriptTests(EngineTestCase):
    def test_ctcp_command(self):
        self.load("alias whatclient ctcp $1 version\nalias many ctcp a,b version\nalias bare ctcp bob\n")
        self.engine.call_alias("whatclient", "bob", {})
        self.assertEqual(self.host.commands, ["/ctcp bob version"])
        for alias, said in (("many", "one person at a time"), ("bare", "needs a nickname")):
            with self.assertRaisesRegex(ScriptError, said):
                self.engine.call_alias(alias, "", {})
        self.assertEqual(self.host.commands, ["/ctcp bob version"], "refused")

    def test_ctcpreply_event(self):
        self.load("on *:CTCPREPLY:VERSION*:{\n  echo $nick uses $2-\n}\n")
        ctx = {"nick": "bob", "chan": "", "target": "bob", "text": "VERSION mIRC 7.7", "server": "Libera"}
        self.engine.fire("CTCPREPLY", ctx)
        self.engine.fire("CTCPREPLY", {**ctx, "text": "PING 123"})
        self.assertEqual(self.host.echoes, ["bob uses mIRC 7.7"])

    def test_example_script_loads(self):
        from simple_irc.scripting.script_host import EXAMPLE_SCRIPT

        _, messages = self.load(EXAMPLE_SCRIPT)
        self.assertFalse([m for m in messages if "CTCP" in m.upper() or "skipped" in m], messages)


class FiringTests(unittest.TestCase):
    def test_every_answer_reaches_scripts(self):
        conn = connected()
        conn.handle_line(":bob!u@h NOTICE Apple :\x01VERSION mIRC 7\x01")
        self.assertEqual(conn.frame.script_events[-1][0], "CTCPREPLY")
        self.assertEqual(conn.frame.script_events[-1][1]["text"], "VERSION mIRC 7")
        self.assertEqual(conn.frame.script_events[-1][1]["nick"], "bob")


if __name__ == "__main__":
    unittest.main()
