"""Releases 4.45 to 4.47: Tab finishing channel names (tab_channels), Escape
emptying the typing box (escape_clears), and a warning when you address someone
who is not in the channel (warn_not_here). All are off at first."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.network.channel_list import ListedChannel
from test_window import WindowTestCase, settle


class TabEscapeWarnTests(WindowTestCase):
    def said(self):
        return self.speaker.spoken[-1]

    def choose(self, **changes):
        self.frame.settings = replace(self.frame.settings, **changes)

    def press(self, code):
        event = mock.Mock()
        event.GetKeyCode.return_value = code
        event.ControlDown.return_value = False
        event.AltDown.return_value = False
        event.ShiftDown.return_value = False
        self.frame.typing.on_key(event)
        return event

    def type_in(self, text):
        box = self.frame.input_box
        box.SetValue(text)
        box.SetInsertionPointEnd()

    def test_all_off_at_first(self):
        settings = self.frame.settings
        self.assertFalse(settings.tab_channels or settings.escape_clears or settings.warn_not_here)

    def test_tab_finishes_channels(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #python")
        settle()
        conn.channel_list.channels = [ListedChannel("#pygame", 40, ""), ListedChannel("#python", 900, "")]
        self.choose(tab_channels=True)
        self.type_in("come to #py")
        self.press(wx.WXK_TAB)
        self.assertEqual(self.frame.input_box.GetValue(), "come to #python ")
        self.press(wx.WXK_TAB)  # the next: one /list found, not a second #python
        self.assertEqual(self.frame.input_box.GetValue(), "come to #pygame ")
        self.type_in("#zz")
        self.press(wx.WXK_TAB)
        self.assertEqual(self.said(), "No channel starts with #zz.")

    def test_escape_empties_and_up_brings_it_back(self):
        self.sign_in()
        self.type_in("half a thought")
        event = self.press(wx.WXK_ESCAPE)
        self.assertEqual(self.frame.input_box.GetValue(), "half a thought", "off at first")
        event.Skip.assert_called()
        self.choose(escape_clears=True)
        self.press(wx.WXK_ESCAPE)
        self.assertEqual(self.frame.input_box.GetValue(), "")
        self.assertEqual(self.said(), "Cleared. Up brings it back.")
        self.press(wx.WXK_UP)
        self.assertEqual(self.frame.input_box.GetValue(), "half a thought")

    def test_warns_when_not_here(self):
        conn = self.sign_in()
        conn.handle_line(":dave!u@h PRIVMSG #test :bye all")
        conn.handle_line(":dave!u@h PART #test")
        settle()
        self.choose(warn_not_here=True)
        self.frame.commands.send_text("dave: are you there?")
        settle()
        self.assertEqual(self.said(), "dave is not in #test.")
        sent = [line for line in self.lines() if "dave: are you there?" in line]
        self.assertTrue(sent, "it was still sent")

    def test_no_warning_for_people_here_or_plain_words(self):
        conn = self.sign_in()
        self.choose(warn_not_here=True)
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        settle()
        before = len(self.speaker.spoken)
        self.frame.commands.send_text("bob: hello")  # bob is here
        self.frame.commands.send_text("Note: nobody called Note was ever seen")
        spoken = self.speaker.spoken[before:]
        self.assertFalse([line for line in spoken if "is not in" in line], spoken)
