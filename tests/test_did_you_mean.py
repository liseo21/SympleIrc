"""Release 4.48: "Did you mean /join?" after a mistyped command such as /jion,
when suggest_commands is on. Off at first, keeping the old message."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.typing_helpers import closest_commands
from test_window import WindowTestCase, settle


class DidYouMeanTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.sign_in()

    def said(self):
        settle()
        return self.lines()[-1].split(" ", 1)[1]

    def test_off_at_first_keeps_the_old_message(self):
        self.assertFalse(self.frame.settings.suggest_commands)
        self.frame.commands.handle("/jion #python")
        self.assertEqual(self.said(), "Unknown command. Type /help for the list.")

    def test_suggests_the_closest_command(self):
        self.frame.settings = replace(self.frame.settings, suggest_commands=True)
        self.frame.commands.handle("/jion #python")
        self.assertEqual(self.said(), "Unknown command /jion. Did you mean /join?")

    def test_two_close_ones(self):
        self.frame.settings = replace(self.frame.settings, suggest_commands=True)
        self.frame.commands.handle("/topc")
        self.assertEqual(self.said(), "Unknown command /topc. Did you mean /topic or /topics?")

    def test_nothing_close_keeps_the_old_message(self):
        self.frame.settings = replace(self.frame.settings, suggest_commands=True)
        self.frame.commands.handle("/xyzzy")
        self.assertEqual(self.said(), "Unknown command. Type /help for the list.")

    def test_closest_commands(self):
        self.assertEqual(closest_commands("HLEP"), ["help"])
        self.assertEqual(closest_commands("prat"), ["part"])
        self.assertEqual(closest_commands("xyzzy"), [])
