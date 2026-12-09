"""Releases 3.63 to 3.65: snoozing every channel (/snoozeall), what one person
said (/from) and copying the latest messages (/copylast), in snooze_from_copy.py."""

import time
import unittest
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from test_window import WindowTestCase, settle


class SnoozeAllTests(unittest.TestCase):
    def test_channels_only(self):
        conn = make_connection(FakeFrame())
        registered(conn)
        conn.all_snoozed = time.time() + 600
        conn.handle_line(":bob!u@h PRIVMSG #test :chatter")
        self.assertFalse(conn.frame.messages[-1].speak)
        conn.handle_line(f":bob!u@h PRIVMSG #test :hi {conn.nick}")
        self.assertTrue(conn.frame.messages[-1].speak, "a mention")
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :private")
        self.assertTrue(conn.frame.messages[-1].speak, "a private message")
        with mock.patch("simple_irc.network.server_connection.time.time", return_value=time.time() + 601):
            self.assertEqual(conn.speech_mode("#test"), "all")
        self.assertEqual(conn.all_snoozed, 0.0)


class SnoozeAllWindowTests(WindowTestCase):
    def test_typed(self):
        conn = self.sign_in()
        self.frame.commands.handle("/snoozeall")
        self.assertIn("Every channel speaks as you chose", self.speaker.spoken[-1])
        self.frame.commands.handle("/snoozeall 30m")
        self.assertIn("Every channel is snoozed for 30 minutes, until", self.speaker.spoken[-1])
        self.assertTrue(all(c.all_snoozed for c in self.frame.connections))
        self.frame.commands.handle("/snoozeall")
        self.assertIn("Every channel is snoozed until", self.speaker.spoken[-1])
        self.frame.commands.handle("/snooze 10m")
        self.frame.commands.handle("/snooze off")
        self.assertIn("still snoozed, with every channel", self.speaker.spoken[-1])
        self.frame.commands.handle("/where")
        self.assertIn("snoozed until", self.speaker.spoken[-1])
        self.frame.commands.handle("/snoozeall off")
        self.assertEqual(self.speaker.spoken[-1], "Every channel is awake: they speak as before.")
        self.assertEqual(conn.speech_mode("#test"), "all")
        self.frame.commands.handle("/snoozeall soon")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])


class FromTests(WindowTestCase):
    def test_from(self):
        conn = self.sign_in()
        self.frame.commands.handle("/from carol")
        self.assertEqual(
            self.speaker.spoken[-1], "carol has not said anything in #test since the program started."
        )
        for n in range(1, 8):
            conn.handle_line(f":carol!u@h PRIVMSG #test :line {n}")
            conn.handle_line(":dave!u@h PRIVMSG #test :between")
        settle()
        self.frame.commands.handle("/from @Carol")
        self.assertEqual(
            self.speaker.spoken[-1],
            "Last 5 messages from carol in #test: line 3. line 4. line 5. line 6. line 7",
        )
        self.frame.commands.handle("/from carol 1")
        self.assertEqual(self.speaker.spoken[-1], "The last message from carol in #test: line 7")
        self.frame.commands.handle("/from")
        self.assertIn("Usage: /from", self.speaker.spoken[-1])


class CopyLastTests(WindowTestCase):
    def test_copy(self):
        conn = self.sign_in()
        self.frame.commands.handle("/copylast")
        self.assertIn("see https://example.com apple", self.copied[-1])
        self.assertTrue(self.speaker.spoken[-1].startswith("Copied: "))
        conn.handle_line(":carol!u@h PRIVMSG #test :two")
        conn.handle_line(":carol!u@h PRIVMSG #test :three")
        settle()
        self.frame.commands.handle("/copylast 2")
        self.assertEqual(self.copied[-1].count("\n"), 1)
        self.assertTrue(self.copied[-1].endswith("three"))
        self.assertEqual(self.speaker.spoken[-1], "Copied the last 2 messages.")
        self.frame.commands.handle("/copylast lots")
        self.assertIn("Usage: /copylast", self.speaker.spoken[-1])

    def test_key(self):
        self.assertIn(("Alt+Shift+C", "/copylast", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+C"))
