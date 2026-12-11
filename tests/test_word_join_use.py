"""Releases 4.81 to 4.83: Control+Backspace deletes a word (ctrl_backspace, off at
first), joining the channel named in a message (Alt+F9), and taking a message's
words into the typing box (Control+F9)."""

from dataclasses import replace

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.review_buffer import CHANNEL_NAME
from simple_irc.ui.typing_helpers import word_before
from test_window import WindowTestCase, settle


class WordBeforeTests(WindowTestCase):
    def test_word_before(self):
        self.assertEqual(word_before("hello there", 11), 6)
        self.assertEqual(word_before("hello there  ", 13), 6)
        self.assertEqual(word_before("hello", 5), 0)
        self.assertEqual(word_before("hello there", 5), 0)
        self.assertEqual(word_before("", 0), 0)

    def key(self, code, control=True):
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(code)
        event.SetControlDown(control)
        skipped = []
        event.Skip = lambda skip=True: skipped.append(skip)  # pyright: ignore[reportAttributeAccessIssue]
        self.frame.typing.on_key(event)
        return bool(skipped)

    def test_off_at_first(self):
        box = self.frame.input_box
        box.SetValue("hello there")
        box.SetInsertionPointEnd()
        self.assertTrue(self.key(wx.WXK_BACK))  # left to Windows, as before
        self.assertEqual(box.GetValue(), "hello there")

    def test_ctrl_backspace(self):
        self.frame.settings = replace(self.frame.settings, ctrl_backspace=True)
        box = self.frame.input_box
        box.SetValue("hello there friend")
        box.SetInsertionPointEnd()
        self.assertFalse(self.key(wx.WXK_BACK))
        self.assertEqual(box.GetValue(), "hello there ")
        self.assertEqual(self.speaker.spoken[-1], "Deleted friend.")
        self.key(wx.WXK_BACK)
        self.assertEqual(box.GetValue(), "hello ")
        box.SetInsertionPoint(0)
        self.key(wx.WXK_BACK)
        self.assertEqual(self.speaker.spoken[-1], "Nothing before the cursor.")
        self.assertTrue(self.key(wx.WXK_BACK, control=False))  # plain Backspace is untouched


class JoinUseTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def hear(self, who, text):
        self.conn.handle_line(f":{who}!u@h PRIVMSG #test :{text}")
        settle()

    def test_channel_names(self):
        self.assertEqual(CHANNEL_NAME.findall("come to #python-help."), ["#python-help"])
        self.assertEqual(CHANNEL_NAME.findall("try #a, or &b!"), ["#a", "&b"])
        self.assertEqual(CHANNEL_NAME.findall("I use C# and issue #"), [])

    def test_join_this(self):
        self.hear("carol", "come to #python-help or #rust.")
        self.frame.commands.handle("/jointhis")
        self.assertIn("JOIN #python-help", self.conn.sent)
        self.assertEqual(self.speaker.spoken[-1], "Joining #python-help. It also names #rust.")

    def test_join_this_none(self):
        self.hear("carol", "no channels here")
        self.frame.commands.handle("/jointhis")
        self.assertEqual(self.speaker.spoken[-1], "That message names no channel.")
        self.assertFalse([line for line in self.conn.sent if line.startswith("JOIN")])

    def test_use_this(self):
        self.hear("carol", "try /join #help")
        self.frame.input_box.SetValue("half typed")
        self.frame.commands.handle("/usethis")
        self.assertEqual(self.frame.input_box.GetValue(), "try /join #help")
        self.assertEqual(self.speaker.spoken[-1], "In the typing box: try /join #help")
        self.assertEqual(self.frame.typing.history.older("try /join #help"), "half typed")

    def test_use_this_action(self):
        self.hear("carol", "\x01ACTION waves at everyone\x01")
        self.frame.commands.handle("/usethis")
        self.assertEqual(self.frame.input_box.GetValue(), "waves at everyone")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+F9"], "/jointhis")
        self.assertEqual(keys["Ctrl+F9"], "/usethis")
