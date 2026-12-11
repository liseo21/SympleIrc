"""Releases 6.8 to 7.0: fill-in words in saved phrases, key help (/keyhelp,
Control+Shift+6), and /whatsnew."""

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.app_info import VERSION
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui import key_help_news
from test_window import WindowTestCase, settle


def key_event(code, control=False, alt=False, shift=False):
    event = wx.KeyEvent(wx.wxEVT_CHAR_HOOK)
    event.SetKeyCode(code)
    event.SetControlDown(control)
    event.SetAltDown(alt)
    event.SetShiftDown(shift)
    return event


class PhraseWordsTests(WindowTestCase):
    def test_filled_in(self):
        conn = self.sign_in()
        box = self.frame.input_box
        self.frame.commands.handle("/phrase add thanks = thanks {name}, from {me} in {channel}")
        conn.handle_line(":carol!u@h PRIVMSG #test :hello")
        settle()
        self.frame.commands.handle("/phrase thanks")
        self.assertEqual(box.GetValue(), "thanks carol, from Apple in #test")
        self.frame.commands.handle("/phrase add plain {unknown} words")
        self.frame.commands.handle("/phrase 2")
        self.assertEqual(box.GetValue(), "plain {unknown} words")


class KeyHelpTests(WindowTestCase):
    def test_key_help(self):
        self.sign_in()
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+6"], "/keyhelp")
        frame = self.frame
        self.assertFalse(frame.key_help)
        frame.commands.handle("/keyhelp")
        self.assertTrue(frame.key_help)
        self.assertIn("Key help on", self.speaker.spoken[-1])
        box = frame.input_box
        box.SetValue("")
        frame.review.on_key(key_event(ord("4"), control=True, shift=True))
        said = self.speaker.spoken[-1]
        self.assertIn("Control+Shift+4: Put the name of whoever last spoke", said)
        self.assertIn("(/namelast)", said)
        self.assertEqual(box.GetValue(), "", "the key was not done")
        frame.review.on_key(key_event(wx.WXK_F11, shift=True, control=True, alt=True))
        self.assertIn("no command of its own", self.speaker.spoken[-1])
        spoken = len(self.speaker.spoken)
        frame.review.on_key(key_event(wx.WXK_SHIFT, shift=True))
        self.assertEqual(len(self.speaker.spoken), spoken, "Shift on its own says nothing")
        frame.review.on_key(key_event(wx.WXK_ESCAPE))
        self.assertFalse(frame.key_help)
        self.assertEqual(self.speaker.spoken[-1], "Key help off.")
        frame.commands.handle("/keyhelp")
        frame.review.on_key(key_event(ord("6"), control=True, shift=True))
        self.assertFalse(frame.key_help, "its own key turns it off")


class WhatsNewTests(WindowTestCase):
    def test_whats_new(self):
        notes = "NEW IN 2.0\n\n- One thing, which goes\n  on here.\n- Another.\n\nNEW IN 1.9\n\n- Old.\n"
        self.assertEqual(
            key_help_news.whats_new(notes, "2.0"), "New in 2.0: One thing, which goes on here. Another."
        )
        self.assertEqual(key_help_news.whats_new(notes, "3.0"), "")
        self.sign_in()
        self.frame.commands.handle("/whatsnew")
        self.assertTrue(self.speaker.spoken[-1].startswith(f"New in {VERSION}: "), self.speaker.spoken[-1])
