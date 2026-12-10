"""Release 3.98: the quietest channels (/quietest), in quietest.py."""

import time
from collections import deque
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class QuietestTests(WindowTestCase):
    def test_not_in_channels(self):
        self.frame.commands.handle("/quietest")
        self.assertEqual(self.speaker.spoken[-1], "You are not in any channels.")

    def test_quietest_first(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        conn.handle_line(":Apple!u@h JOIN #help")
        settle()
        conn.handle_line(":carol!u@h PRIVMSG #other :hi")
        settle()
        later = time.time() + 600
        with mock.patch("simple_irc.ui.quietest.time.time", return_value=later):
            self.frame.commands.handle("/quietest")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("Quietest first: #help on Local, no messages since"), said)
        self.assertIn("#test on Local, 10 minutes", said)
        self.assertIn("#other on Local, 10 minutes", said)
        self.assertLess(said.index("#help"), said.index("#test"))

    def test_more_recent_is_later(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        start = time.time()
        conn.spoken["#test"] = deque([(start - 300, "bob")])
        conn.spoken["#other"] = deque([(start - 30, "dave")])
        with mock.patch("simple_irc.ui.quietest.time.time", return_value=start):
            self.frame.commands.handle("/quietest")
        said = self.speaker.spoken[-1]
        self.assertEqual(said, "Quietest first: #test on Local, 5 minutes; #other on Local, 30 seconds.")

    def test_in_help_and_actions(self):
        from simple_irc.ui import actions, typed_commands

        self.assertIn("quietest", typed_commands.COMMANDS)
        self.assertIn("/quietest", [command for command, _ in actions.ACTIONS])
        self.assertIn("slash quietest", typed_commands.HELP.lower())
