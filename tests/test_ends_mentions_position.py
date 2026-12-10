"""Releases 4.28 to 4.30: the oldest and newest message (Alt+Shift+Home and End),
stepping through messages that name you (Control+Shift+Page Up and Down), and
where you are reading (Alt+Shift+H, /position)."""

from datetime import datetime, timedelta
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class EndsMentionsPositionTests(WindowTestCase):
    def talk(self, conn):
        for line in (
            ":carol!u@h PRIVMSG #test :plain one",
            ":bob!u@h PRIVMSG #test :hi Apple",
            ":carol!u@h PRIVMSG #test :plain two",
        ):
            conn.handle_line(line)
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_oldest_and_newest(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.commands.handle("/oldest")
        self.assertTrue(self.said().startswith("Oldest. "))
        self.assertIn("example.com", self.said())
        self.frame.review.step("chat", 1)  # Alt+Shift+Right goes on from there
        self.assertIn("hello there", self.said())
        self.frame.commands.handle("/newest")
        self.assertEqual(self.said(), "Newest. Local, carol: plain two")

    def test_the_home_and_end_keys(self):
        conn = self.sign_in()
        self.talk(conn)
        event = mock.Mock()
        event.GetKeyCode.return_value = wx.WXK_END
        event.ControlDown.return_value = False
        event.AltDown.return_value = True
        event.ShiftDown.return_value = True
        self.frame.review.on_key(event)
        self.assertEqual(self.said(), "Newest. Local, carol: plain two")
        event.Skip.assert_not_called()

    def test_nothing_yet(self):
        self.frame.commands.handle("/oldest")
        self.assertEqual(self.said(), "Nothing here yet.")
        self.frame.commands.handle("/mentionback")
        self.assertEqual(self.said(), "No messages that name you yet.")

    def test_steps_through_mentions(self):
        conn = self.sign_in()
        self.talk(conn)
        self.frame.commands.handle("/mentionback")
        self.assertEqual(self.said(), "Local, bob: hi Apple")
        self.frame.review.step("chat", 1)  # read on around it
        self.assertEqual(self.said(), "Local, carol: plain two")
        self.frame.commands.handle("/mentionback")
        self.assertEqual(self.said(), "Local, bob: hi Apple")
        self.frame.commands.handle("/mentionback")
        self.assertIn("example.com apple", self.said())
        self.frame.commands.handle("/mentionback")
        self.assertEqual(self.said(), "No earlier message that names you.")
        self.frame.commands.handle("/mentionnext")
        self.assertEqual(self.said(), "Local, bob: hi Apple")
        self.frame.commands.handle("/mentionnext")
        self.assertEqual(self.said(), "No later message that names you.")

    def test_position(self):
        conn = self.sign_in()
        self.talk(conn)
        review = self.frame.review
        self.frame.commands.handle("/position")
        self.assertEqual(self.said(), f"After the newest message. There are {len(review.history)}.")
        self.frame.commands.handle("/mentionback")
        now = review.history_times[-2] + timedelta(minutes=3)
        place = len(review.history) - 1
        self.assertTrue(review.position_text(now).startswith(f"Message {place} of {place + 1}, from bob, "))
        self.assertTrue(review.position_text(now).endswith(", 3 minutes ago."))
        review.step("all", -1)  # Control+Up counts lines instead
        self.assertTrue(review.position_text().startswith(f"Line {len(review.all_lines)} of "))

    def test_position_with_nothing(self):
        self.assertEqual(self.frame.review.position_text(datetime.now()), "Nothing here yet.")

    def test_keys_are_bound(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+PageUp"], "/mentionback")
        self.assertEqual(keys["Ctrl+Shift+PageDown"], "/mentionnext")
        self.assertEqual(keys["Alt+Shift+H"], "/position")
