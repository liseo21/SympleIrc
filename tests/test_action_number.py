"""Releases 4.67 and 4.68: Shift+Enter sends as /me (shift_enter_action), and the
reading keys say where each message is, such as "12 of 40" (say_number). Both are
off at first."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class ActionNumberTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()
        review = self.frame.review
        for who, text in (("carol", "carol: one"), ("dave", "dave: two"), ("carol", "carol: three")):
            review.record(text, chat=True, mention=False, who=who, where=(self.conn, "#test"))

    def said(self):
        return self.speaker.spoken[-1]

    def shift_enter(self):
        event = mock.Mock()
        event.GetKeyCode.return_value = wx.WXK_RETURN
        event.ControlDown.return_value = False
        event.AltDown.return_value = False
        event.ShiftDown.return_value = True
        self.frame.typing.on_key(event)
        settle()
        return event

    def test_shift_enter_off_at_first(self):
        self.frame.input_box.SetValue("waves")
        event = self.shift_enter()
        event.Skip.assert_called()
        self.assertEqual(self.conn.sent, [])

    def test_shift_enter_action(self):
        self.frame.settings = replace(self.frame.settings, shift_enter_action=True)
        self.frame.input_box.SetValue("waves")
        self.shift_enter()
        self.assertIn("PRIVMSG #test :\x01ACTION waves\x01", self.conn.sent)
        self.assertEqual(self.frame.input_box.GetValue(), "")

    def test_shift_enter_leaves_commands_alone(self):
        self.frame.settings = replace(self.frame.settings, shift_enter_action=True)
        self.frame.input_box.SetValue("/me already")
        event = self.shift_enter()
        event.Skip.assert_called()

    def test_say_number(self):
        self.frame.settings = replace(self.frame.settings, say_number=True)
        review = self.frame.review
        total = len(review.history)
        review.step("chat", -1)
        self.assertEqual(self.said(), f"carol: three. {total} of {total}.")
