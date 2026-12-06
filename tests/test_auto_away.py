"""Going away by yourself (release 1.8): ui/auto_away.py and the Away tab of settings."""

import unittest
from dataclasses import replace
from unittest import mock

from support import make_profile

from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    MAX_AWAY_MESSAGE,
    clean_away_message,
    clean_away_minutes,
    settings_from_data,
)
from simple_irc.ui import auto_away
from simple_irc.ui.settings_dialog import TABS, SettingsDialog
from test_window import WindowTestCase, settle


class AwayTestCase(WindowTestCase):
    settings_changes = {"away_minutes": 10}

    def setUp(self):
        super().setUp()
        self.idle: float | None = 0.0
        self.enterContext(mock.patch.object(auto_away, "idle_seconds", lambda: self.idle))
        self.conn = self.sign_in()
        self.conn.sent.clear()
        self.spoken_before = len(self.speaker.spoken)

    def wait(self, seconds):
        self.idle = seconds
        self.frame.auto_away.check()
        settle()

    def last(self):
        """The newest line, without its time, or the server's name (two are set up)."""
        return self.lines()[-1].split(" ", 1)[-1].removeprefix("Local, ")


class AutoAwayTests(AwayTestCase):
    def test_away_and_back(self):
        self.wait(9 * 60)
        self.assertEqual(self.conn.sent, [], "not yet")
        self.wait(10 * 60)
        self.assertEqual(self.conn.sent, ["AWAY :Away from the computer"])
        self.conn.handle_line(":srv 306 Apple :You have been marked as being away")
        settle()
        self.assertEqual(self.last(), "Marked away, as you have not used the computer for 10 minutes.")
        self.wait(11 * 60)
        self.assertEqual(self.conn.sent, ["AWAY :Away from the computer"], "only once")
        self.wait(1)
        self.assertEqual(self.conn.sent[-1], "AWAY")
        self.conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        settle()
        self.assertEqual(self.last(), "Marked back, as you are using the computer again.")
        self.assertEqual(len(self.speaker.spoken), self.spoken_before, "none of it is spoken")

    def test_your_own_message(self):
        self.frame.settings = replace(self.frame.settings, away_message="Making tea")
        self.wait(3600)
        self.assertEqual(self.conn.sent, ["AWAY :Making tea"])

    def test_never_with_0(self):
        self.frame.settings = replace(self.frame.settings, away_minutes=0)
        self.wait(10**6)
        self.assertEqual(self.conn.sent, [])

    def test_switched_off_while_away_comes_back(self):
        self.wait(3600)
        self.frame.settings = replace(self.frame.settings, away_minutes=0)
        self.wait(3600)
        self.assertEqual(self.conn.sent[-1], "AWAY")

    def test_your_own_away_is_left_alone(self):
        self.frame.commands.handle("/away lunch")
        self.wait(3600)
        self.wait(1)
        self.assertEqual(self.conn.sent, ["AWAY :lunch"], "neither marked away nor back by itself")
        self.conn.handle_line(":srv 306 Apple :You have been marked as being away")
        settle()
        self.assertIn("Type /away on its own", self.last())

    def test_away_by_hand_then_back_by_hand(self):
        self.wait(3600)
        self.frame.commands.handle("/away")  # you are back, and said so
        self.assertFalse(self.conn.auto_away)
        self.conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        settle()
        self.assertEqual(self.last(), "You are no longer marked as away.")

    def test_a_server_that_reconnects_is_marked_again(self):
        self.wait(3600)
        self.conn.auto_away = False  # what a lost connection does
        self.conn.sent.clear()
        self.wait(3700)
        self.assertEqual(self.conn.sent, ["AWAY :Away from the computer"])

    def test_servers_not_connected_are_skipped(self):
        other = self.frame.connections[1]
        self.wait(3600)
        self.assertFalse(other.auto_away)

    def test_windows_cannot_say(self):
        self.wait(None)
        self.assertEqual(self.conn.sent, [])


class AwaySettingsTests(unittest.TestCase):
    def test_cleaning(self):
        for raw, kept in ((30, 30), (0, 0), (-1, 0), (24 * 60 + 1, 0), (True, 0), ("5", 0), (None, 0)):
            with self.subTest(raw=raw):
                self.assertEqual(clean_away_minutes(raw), kept)
        self.assertEqual(clean_away_message("  out\r\nfor\x02 lunch "), "out for lunch")
        self.assertEqual(len(clean_away_message("x" * 1000)), MAX_AWAY_MESSAGE)
        self.assertEqual(clean_away_message(5), "")
        settings = settings_from_data({"away_minutes": 99999, "away_message": "Gone\n"})
        self.assertEqual((settings.away_minutes, settings.away_message), (0, "Gone"))

    def test_the_tab(self):
        self.assertIn("Away", TABS)
        dialog = SettingsDialog(None, replace(DEFAULT_SETTINGS, servers=(make_profile(),)))  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        self.assertEqual(dialog.away_minutes_box.GetValue(), 0, "never, at first")
        dialog.away_minutes_box.SetValue(20)
        dialog.away_message_box.SetValue(" At\tlunch ")
        chosen = dialog.get_settings()
        self.assertEqual((chosen.away_minutes, chosen.away_message), (20, "At lunch"))


if __name__ == "__main__":
    unittest.main()
