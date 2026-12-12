"""Releases 7.8 to 8.0: /hush bob 30m for a while, words in capitals said in ordinary
letters (calm_capitals), and waiting 3 seconds before sending so Escape can take a
message back (wait_to_send, /takeback)."""

import time
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui.main_window import calm_capitals
from test_window import WindowTestCase, settle


class TimedHushTests(WindowTestCase):
    def test_hush_for_a_while(self):
        conn = self.sign_in()
        self.frame.commands.handle("/hush bob 30m")
        self.assertIn("bob is hushed for 30 minutes", self.speaker.spoken[-1])
        self.assertEqual(self.frame.settings.hushed, ())  # not kept for good
        self.assertTrue(conn.is_hushed("BOB"))
        self.frame.commands.handle("/hush")
        self.assertIn("bob for", self.speaker.spoken[-1])
        spoken = len(self.speaker.spoken)
        conn.handle_line(":bob!u@h PRIVMSG #test :quiet please")
        settle()
        self.assertEqual(len(self.speaker.spoken), spoken)
        with mock.patch.object(time, "time", return_value=time.time() + 31 * 60):
            self.assertFalse(conn.is_hushed("bob"))  # the time is up
        self.frame.commands.handle("/hush bob 30m")
        self.frame.commands.handle("/unhush bob")
        self.assertEqual(self.speaker.spoken[-1], "bob is spoken again.")
        self.assertFalse(conn.is_hushed("bob"))
        self.frame.commands.handle("/hush bob soon")
        self.assertIn("Usage: /hush name, or /hush name and a time", self.speaker.spoken[-1])

    def test_for_good_replaces_a_while(self):
        conn = self.sign_in()
        self.frame.commands.handle("/hush bob 30m")
        self.frame.commands.handle("/hush bob")
        self.assertEqual(self.frame.settings.hushed, ("bob",))
        self.assertEqual(conn.hushed_until, {})


class CapitalsTests(WindowTestCase):
    settings_changes = {"calm_capitals": True}

    def test_words_in_capitals(self):
        self.assertEqual(calm_capitals("bob: I AM SO HAPPY!!"), "bob: i am so happy!!")
        self.assertEqual(calm_capitals("WHAT, NO WAY?"), "what, no way?")
        self.assertEqual(calm_capitals("my USB stick"), "my USB stick")  # one word is left alone
        self.assertEqual(calm_capitals("I A"), "I A")  # too short
        self.assertFalse(DEFAULT_SETTINGS.calm_capitals)

    def test_spoken_not_shown(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :STOP THAT NOW")
        settle()
        self.assertIn("stop that now", self.speaker.spoken[-1])
        self.assertTrue(self.lines()[-1].endswith("STOP THAT NOW"))


class TakeBackTests(WindowTestCase):
    settings_changes = {"wait_to_send": True}

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def escape(self):
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_ESCAPE)
        self.frame.typing.on_key(event)

    def test_waits_then_sends(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.enter("hello all")
        self.assertEqual(conn.sent, [])
        self.assertEqual(self.speaker.spoken[-1], "Sending. Escape takes it back.")
        self.frame.commands.waiting.send_now()  # the 3 seconds are up
        self.assertEqual(conn.sent, ["PRIVMSG #test :hello all"])

    def test_escape_takes_it_back(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.enter("oops wrong")
        self.escape()
        self.assertEqual(self.frame.input_box.GetValue(), "oops wrong")
        self.assertIn("Taken back", self.speaker.spoken[-1])
        self.frame.commands.waiting.send_now()
        self.assertEqual(conn.sent, [])

    def test_takeback_command_and_next_message(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.enter("/takeback")
        self.assertIn("Nothing is waiting to be sent", self.speaker.spoken[-1])
        self.enter("first")
        self.enter("second")  # the first goes now
        self.assertEqual(conn.sent, ["PRIVMSG #test :first"])
        self.enter("/takeback")
        self.assertEqual(self.frame.input_box.GetValue(), "second")
        self.assertEqual(conn.sent, ["PRIVMSG #test :first"])

    def test_not_sent_after_moving(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.enter("for test only")
        conn.channel = "#other"
        self.frame.commands.waiting.send_now()
        self.assertEqual(conn.sent, [])
        self.assertIn("Not sent, because you moved", self.speaker.spoken[-1])
        self.assertEqual(self.frame.input_box.GetValue(), "for test only")
