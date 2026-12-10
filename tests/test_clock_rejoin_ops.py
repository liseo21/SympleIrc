"""Releases 3.84 to 3.86: /clock, /rejoin and /ops."""

import time

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.ui.clock_rejoin_ops import clock_text
from test_window import WindowTestCase, settle


class ClockTests(WindowTestCase):
    def test_words(self):
        moment = time.struct_time((2026, 12, 10, 15, 42, 0, 3, 344, 0))
        self.assertEqual(clock_text(moment), "3:42 PM, Thursday 10 December")
        midnight = time.struct_time((2026, 1, 5, 0, 7, 0, 0, 5, 0))
        self.assertEqual(clock_text(midnight), "12:07 AM, Monday 5 January")

    def test_command_and_key(self):
        self.frame.commands.handle("/clock")
        self.assertRegex(self.speaker.spoken[-1], r"^\d{1,2}:\d\d [AP]M, \w+day \d{1,2} \w+\.$")
        self.assertIn(("Alt+Shift+T", "/clock", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+T"))


class RejoinTests(WindowTestCase):
    def test_rejoin(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/rejoin")
        self.assertEqual(conn.sent[-2:], ["PART #test :Rejoining", "JOIN #test"])
        self.assertEqual(self.speaker.spoken[-1], "Rejoining #test.")

    def test_not_in_a_channel(self):
        conn = self.sign_in()
        conn.channel = "bob"
        self.frame.commands.handle("/rejoin")
        self.assertEqual(self.speaker.spoken[-1], "Go to a channel first.")


class OpsTests(WindowTestCase):
    def test_ops(self):
        conn = self.sign_in()
        self.frame.commands.handle("/ops")
        self.assertEqual(self.speaker.spoken[-1], "1 operator in #test: bob.")
        conn.handle_line(":carol!c@h JOIN #test")
        conn.handle_line(":irc.test MODE #test +h carol")
        conn.members.set_away("carol", True)
        settle()
        self.frame.commands.handle("/ops")
        self.assertEqual(self.speaker.spoken[-1], "2 operators in #test: bob, carol (away).")
        conn.handle_line(":irc.test MODE #test -o-h bob carol")
        settle()
        self.frame.commands.handle("/ops")
        self.assertEqual(
            self.speaker.spoken[-1], "No one in #test is an operator, as far as the server has said."
        )
