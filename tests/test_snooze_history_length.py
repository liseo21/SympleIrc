"""Releases 3.48 to 3.50: snoozing a channel (snooze.py), typing history for each
channel (typing_helpers.py), and how long your message is (message_length.py)."""

import time
import unittest
from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from test_window import WindowTestCase, settle


class SnoozeTests(unittest.TestCase):
    def test_only_mentions_until_it_wakes(self):
        conn = make_connection(FakeFrame())
        registered(conn)
        conn.snooze("#Test", 600)
        conn.handle_line(":bob!u@h PRIVMSG #test :chatter")
        self.assertFalse(conn.frame.messages[-1].speak)
        conn.handle_line(f":bob!u@h PRIVMSG #test :hi {conn.nick}")
        self.assertTrue(conn.frame.messages[-1].speak)
        with mock.patch("simple_irc.network.server_connection.time.time", return_value=time.time() + 601):
            self.assertEqual(conn.speech_mode("#test"), "all")
        self.assertEqual(conn.snoozed, {}, "woken, and forgotten")


class SnoozeWindowTests(WindowTestCase):
    def test_typed(self):
        self.sign_in()
        self.frame.commands.handle("/snooze")
        self.assertIn("#test is not snoozed", self.speaker.spoken[-1])
        self.frame.commands.handle("/snooze 30m")
        self.assertIn("#test is snoozed for 30 minutes, until", self.speaker.spoken[-1])
        self.frame.commands.handle("/snooze")
        self.assertIn("#test is snoozed until", self.speaker.spoken[-1])
        self.frame.commands.handle("/snooze soon")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])
        self.frame.commands.handle("/snooze off")
        self.assertIn("#test is awake", self.speaker.spoken[-1])


class HistoryTests(WindowTestCase):
    def test_each_channel_its_own(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.frame.settings = replace(self.frame.settings, history_per_place=True)
        conn.switch_to("#test")
        self.frame.typing.history.add("in test")
        conn.switch_to("#other")
        self.frame.typing.history.add("in other")
        self.assertEqual(self.frame.typing.history.older(""), "in other")
        self.assertIsNone(self.frame.typing.history.older(""))
        conn.switch_to("#test")
        self.assertEqual(self.frame.typing.history.older(""), "in test")

    def test_shared_unless_chosen(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        conn.switch_to("#test")
        self.frame.typing.history.add("in test")
        conn.switch_to("#other")
        self.assertEqual(self.frame.typing.history.older(""), "in test")
        self.assertFalse(DEFAULT_SETTINGS.history_per_place)


class LengthTests(WindowTestCase):
    def test_length(self):
        self.frame.commands.handle("/length")
        self.assertEqual(self.speaker.spoken[-1], "The typing box is empty.")
        conn = self.sign_in()
        self.frame.input_box.ChangeValue("hello")
        self.frame.commands.handle("/length")
        room = conn.room_for("#test")
        self.assertEqual(self.speaker.spoken[-1], f"5 characters. {room - 5} more fit in one message.")
        self.frame.input_box.ChangeValue("word " * 200)
        self.frame.commands.handle("/length")
        self.assertEqual(self.speaker.spoken[-1], "1000 characters. It will be sent in 3 parts.")
        self.frame.input_box.ChangeValue("/join #x")
        self.frame.commands.handle("/length")
        self.assertEqual(self.speaker.spoken[-1], "8 characters.")

    def test_key(self):
        self.assertIn(("Alt+Shift+L", "/length", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+L"))


if __name__ == "__main__":
    unittest.main()
