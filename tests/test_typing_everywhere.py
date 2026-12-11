"""Release 5.2: the typing click for every channel you are in, not only the one in
front, with the channel's name (typing_everywhere, off at first)."""

from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import Settings
from test_window import WindowTestCase, settle


class TypingEverywhereTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.conn.channel = "#test"

    def clicks(self, **changes):
        self.frame.settings = replace(self.frame.settings, **{"typing_click": True, **changes})
        with mock.patch.object(self.frame, "typing_click") as click:
            self.conn.handle_line("@+typing=active :bob!u@h TAGMSG #other")
            self.conn.handle_line("@+typing=done :bob!u@h TAGMSG #other")
            settle()
        return [call.args[2] for call in click.call_args_list]

    def test_off_at_first(self):
        self.assertFalse(Settings().typing_everywhere)
        self.assertEqual(self.clicks(), [], "only the channel in front")

    def test_every_channel(self):
        self.assertEqual(self.clicks(typing_everywhere=True), ["bob, #other"])

    def test_still_needs_the_click_and_keeps_quiet(self):
        self.assertEqual(self.clicks(typing_everywhere=True, typing_click=False), [])
        self.conn.channel = "#other"
        self.frame.commands.handle("/speak off")
        self.conn.channel = "#test"
        self.assertEqual(self.clicks(typing_everywhere=True), [], "a channel set to speak nothing")
