"""Releases 5.8 to 6.0: /channel with part of a name, how many new messages when
you move (move_counts, off at first), and Tab finishing words people used in the
channel (tab_words, off at first)."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import Settings
from test_window import WindowTestCase, settle


class ChannelMoveWordsTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        for channel in ("#python", "#pygame"):
            self.conn.handle_line(f":Apple!u@h JOIN {channel}")
        settle()
        self.conn.channel = "#test"

    def said(self):
        return self.speaker.spoken[-1]

    def choose(self, **changes):
        self.frame.settings = replace(self.frame.settings, **changes)

    def test_off_at_first(self):
        self.assertFalse(Settings().move_counts)
        self.assertFalse(Settings().tab_words)

    def test_channel_by_part_of_its_name(self):
        self.frame.commands.handle("/channel game")
        self.assertEqual(self.conn.channel, "#pygame")
        self.frame.commands.handle("/channel py")
        settle()
        self.assertIn("2 have py in their names: #python, #pygame.", self.lines()[-1])
        self.assertEqual(self.conn.channel, "#pygame", "not moved")
        self.frame.commands.handle("/channel #python")
        self.assertEqual(self.conn.channel, "#python")
        self.frame.commands.handle("/channel zzz")
        settle()
        self.assertIn("You are not in #zzz.", self.lines()[-1])

    def test_move_counts(self):
        for _ in range(3):
            self.conn.handle_line(":bob!u@h PRIVMSG #python :hello")
        self.conn.handle_line(":bob!u@h PRIVMSG #python :Apple, there?")
        settle()
        with mock.patch.object(self.frame, "say_after") as after:
            self.frame.commands.handle("/channel #python")
            settle()
            after.assert_not_called()  # off at first
        self.conn.channel = "#test"
        self.conn.handle_line(":bob!u@h PRIVMSG #python :more")
        settle()
        self.choose(move_counts=True)
        with mock.patch.object(self.frame, "say_after") as after:
            self.frame.commands.handle("/channel #python")
            settle()
            wx.Yield()
        after.assert_called_once_with("1 new message.")

    def test_tab_words(self):
        self.conn.handle_line(":bob!u@h PRIVMSG #test :we run Kubernetes and kubectl here")
        settle()
        box = self.frame.input_box
        box.SetValue("I like kube")
        box.SetInsertionPointEnd()
        event = mock.Mock()
        event.GetKeyCode.return_value = wx.WXK_TAB
        event.ControlDown.return_value = event.AltDown.return_value = event.ShiftDown.return_value = False
        self.frame.typing.on_key(event)
        self.assertEqual(self.said(), "No name starts with kube.", "off at first")
        self.choose(tab_words=True)
        self.frame.typing.on_key(event)
        self.assertEqual(box.GetValue(), "I like Kubernetes ")
        self.frame.typing.on_key(event)
        self.assertEqual(box.GetValue(), "I like kubectl ")
        box.SetValue("ku")
        box.SetInsertionPointEnd()
        self.frame.typing.on_key(event)
        self.assertEqual(self.said(), "No name or word starts with ku.", "at least 3 letters")
