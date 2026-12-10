"""Releases 3.79 and 3.80: /back to where you were, and long runs of one
letter said shorter."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from test_window import WindowTestCase, settle


class BackTests(WindowTestCase):
    def go(self, conn, name):
        conn.switch_to(name)
        self.frame.catchup.check()

    def test_back_and_forth(self):
        self.frame.commands.handle("/back")
        self.assertEqual(self.speaker.spoken[-1], "There is nowhere to go back to yet.")
        conn = self.sign_in()
        conn.handle_line(f":{conn.nick}!u@h JOIN #other")
        settle()
        self.go(conn, "#test")
        self.go(conn, "#other")
        self.frame.commands.handle("/back")
        self.assertEqual(conn.channel, "#test")
        self.assertEqual(self.speaker.spoken[-1], "Back in Local, #test.")
        self.frame.commands.handle("/back")
        self.assertEqual(conn.channel, "#other", "again: back where you started")

    def test_a_place_since_left(self):
        conn = self.sign_in()
        conn.handle_line(f":{conn.nick}!u@h JOIN #other")
        settle()
        self.go(conn, "#other")
        self.go(conn, "#test")
        conn.handle_line(f":{conn.nick}!u@h PART #other")
        settle()
        self.frame.commands.handle("/back")
        self.assertEqual(self.speaker.spoken[-1], "The place you were in before is not open any more.")
        self.assertEqual(conn.channel, "#test")

    def test_key(self):
        self.assertIn(("Alt+Shift+B", "/back", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+B"))


class RepeatTests(WindowTestCase):
    def test_said_shorter(self):
        frame = self.frame
        self.assertFalse(DEFAULT_SETTINGS.short_repeats)
        self.assertEqual(frame.spoken("loooool"), "loooool", "off: as before")
        frame.settings = replace(frame.settings, short_repeats=True)
        self.assertEqual(frame.spoken("loooool!!!!!!"), "lool!!")
        self.assertEqual(frame.spoken("wait..."), "wait...", "three are left alone")
        self.assertEqual(frame.spoken("it cost 1000000"), "it cost 1000000", "and numbers")
