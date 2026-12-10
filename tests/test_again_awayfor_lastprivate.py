"""Releases 3.95 to 3.97: /sayagain, /awayfor and /lastprivate."""

import time
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.ui import again_awayfor_lastprivate, speech
from test_window import WindowTestCase, settle


class SayAgainTests(WindowTestCase):
    def test_again(self):
        speech.LAST_SAID = ""
        self.frame.commands.handle("/sayagain")
        self.assertEqual(self.speaker.spoken[-1], "Nothing has been said yet.")
        self.frame.commands.handle("/clock")
        said = self.speaker.spoken[-1]
        self.frame.commands.handle("/sayagain")
        self.assertEqual(self.speaker.spoken[-1], said)
        self.frame.commands.handle("/sayagain")
        self.assertEqual(self.speaker.spoken[-1], said, "again and again")

    def test_key(self):
        self.assertIn(("Alt+Shift+A", "/sayagain", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+A"))


class AwayForTests(WindowTestCase):
    def test_away_then_back(self):
        conn = self.sign_in()
        conn.sent.clear()
        with mock.patch.object(again_awayfor_lastprivate.wx, "CallLater") as later:
            self.frame.commands.handle("/awayfor 30m lunch")
        self.assertEqual(conn.sent[-1], "AWAY :lunch")
        self.assertEqual(
            self.speaker.spoken[-1], "Away for 30 minutes: lunch. You will be marked back by yourself."
        )
        delay, back, target, until = later.call_args.args
        self.assertEqual(delay, 30 * 60 * 1000)
        back(target, until)
        settle()
        self.assertEqual(conn.sent[-1], "AWAY")
        self.assertIn("Your time away is up", self.lines()[-1])

    def test_back_sooner_by_hand(self):
        conn = self.sign_in()
        with mock.patch.object(again_awayfor_lastprivate.wx, "CallLater") as later:
            self.frame.commands.handle("/awayfor 1h")
        self.assertEqual(conn.away_reason, "Away")
        self.frame.commands.handle("/away")
        conn.handle_command("away", "gone for the day")
        conn.sent.clear()
        back, target, until = later.call_args.args[1:]
        back(target, until)
        self.assertEqual(conn.sent, [], "away again by hand since: left alone")

    def test_usage(self):
        self.sign_in()
        self.frame.commands.handle("/awayfor lunch")
        self.assertTrue(self.speaker.spoken[-1].startswith("Usage: /awayfor"))


class LastPrivateTests(WindowTestCase):
    def test_last_private(self):
        conn = self.sign_in()
        self.frame.commands.handle("/lastprivate")
        self.assertEqual(
            self.speaker.spoken[-1], "No one has sent you a private message since the program started."
        )
        conn.handle_line(f":dave!d@h PRIVMSG {conn.nick} :are you there?")
        conn.handle_line(f":erin!e@h PRIVMSG {conn.nick} :\x01ACTION waves\x01")
        settle()
        self.frame.commands.handle("/lastprivate")
        self.assertRegex(self.speaker.spoken[-1], r"^From erin on Local, \d+ seconds? ago: erin waves$")
        self.assertIsNotNone(conn.last_private)
        self.assertLess(time.time() - (conn.last_private or (0.0, ""))[0], 60)
