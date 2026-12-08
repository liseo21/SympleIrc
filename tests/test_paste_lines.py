"""Sending safely (release 2.7): saying how many parts a long message took,
asking before sending pasted lines, and Control+Enter (/addline)."""

import unittest
from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)

from simple_irc.network.multiline import CAP, LINE_BREAK
from simple_irc.settings.key_bindings import DEFAULT_KEYS, parse_key
from simple_irc.ui import paste_lines
from simple_irc.ui.paste_lines import PasteDialog, lines_of
from test_window import WindowTestCase, check_labels, press, settle

LONG = " ".join(["word"] * 250)  # about 1250 letters: several parts


class LinesTests(unittest.TestCase):
    def test_blank_lines_left_out(self):
        self.assertEqual(lines_of("one\r\n\n  two  \nthree\n"), ["one", "two", "three"])

    def test_the_window(self):
        dialog = PasteDialog(None, ["one", "two"], "#python")
        self.addCleanup(dialog.Destroy)
        check_labels(self, dialog)
        self.assertEqual(dialog.GetTitle(), "Send 2 lines to #python?")
        self.assertEqual(dialog.send_button.GetLabel(), "&Send 2 lines")

    def test_the_key(self):
        self.assertIn(("Ctrl+Enter", "/addline", ""), DEFAULT_KEYS)
        self.assertEqual(parse_key("control+enter"), "Ctrl+Enter")


class SendingTestCase(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.press_in_paste = "lines"
        self.clipboard = ""
        self.enterContext(mock.patch.object(paste_lines, "clipboard_text", lambda: self.clipboard))

    def show_modal(self, dialog):
        if isinstance(dialog, PasteDialog):
            self.shown.append("PasteDialog")
            if self.press_in_paste == "lines":
                press(dialog.send_button)
            elif self.press_in_paste == "one":
                press(dialog.one_button)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def paste(self, text):
        self.clipboard = text
        event = mock.Mock()
        self.frame.several.on_paste(event)
        settle()
        return event

    def signed_in(self):
        conn = self.sign_in()
        conn.sent.clear()
        return conn

    def type_and_enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()


class AskOffTests(SendingTestCase):
    def test_paste_as_before(self):
        self.signed_in()
        event = self.paste("one\ntwo")
        event.Skip.assert_called_once()
        self.assertNotIn("PasteDialog", self.shown)

    def test_no_parts_said(self):
        self.signed_in()
        self.type_and_enter(LONG)
        self.assertFalse([said for said in self.speaker.spoken if said.startswith("Sent in")])


class AskOnTests(SendingTestCase):
    settings_changes = {"ask_paste": True, "say_parts": True}

    def test_sending_the_lines(self):
        conn = self.signed_in()
        event = self.paste("one\n\n two\n/quit")
        event.Skip.assert_not_called()
        self.assertEqual(conn.sent, ["PRIVMSG #test :one", "PRIVMSG #test :two", "PRIVMSG #test :/quit"])
        self.assertFalse(self.closed, "a pasted /quit is a message, not a command")

    def test_as_one_line(self):
        conn = self.signed_in()
        self.press_in_paste = "one"
        self.paste("one\ntwo")
        self.assertEqual(conn.sent, ["PRIVMSG #test :one two"])

    def test_cancel(self):
        conn = self.signed_in()
        self.press_in_paste = ""
        self.paste("one\ntwo")
        self.assertEqual(conn.sent, [])

    def test_as_one_message_with_multiline(self):
        """Release 3.4: on a server that offers multiline, with it switched on."""
        conn = self.signed_in()
        self.frame.settings = replace(self.frame.settings, multiline=True)
        conn.caps.offered = {"batch": "", CAP: "max-bytes=4096"}
        conn.caps.enabled = {"batch", CAP}
        self.paste("one\ntwo")
        self.assertTrue(conn.sent[0].startswith("BATCH +"))
        self.assertEqual([line.split(" :", 1)[1] for line in conn.sent[1:-1]], ["one", "two"])
        self.assertTrue(conn.sent[-1].startswith("BATCH -"))
        self.assertTrue(any(f"You: one{LINE_BREAK}two" in said for said in self.lines()))

    def test_one_line_pastes_as_usual(self):
        self.signed_in()
        self.paste("just one").Skip.assert_called_once()

    def test_nowhere_to_send(self):
        self.paste("one\ntwo")
        self.assertNotIn("PasteDialog", self.shown)
        self.assertIn("go to a channel or conversation first", " ".join(self.speaker.spoken))

    def test_parts_said(self):
        conn = self.signed_in()
        self.type_and_enter(LONG)
        parts = len(conn.sent)
        self.assertGreater(parts, 1)
        self.assertIn(f"Sent in {parts} parts.", self.speaker.spoken)


class KeptLinesTests(SendingTestCase):
    def test_control_enter_then_enter(self):
        conn = self.signed_in()
        self.frame.input_box.SetValue("first")
        self.frame.shortcuts.run("/addline")
        self.assertEqual(self.frame.input_box.GetValue(), "")
        self.assertIn("Line 1 kept.", " ".join(self.speaker.spoken))
        self.type_and_enter("/second")
        self.assertEqual(conn.sent, ["PRIVMSG #test :first", "PRIVMSG #test :/second"])
        self.assertEqual(self.frame.several.kept, [])

    def test_escape_throws_them_away(self):
        conn = self.signed_in()
        self.frame.input_box.SetValue("first")
        self.frame.commands.handle("/addline")
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_ESCAPE)
        self.frame.typing.on_key(event)
        self.assertEqual(self.frame.several.kept, [])
        self.assertIn("1 kept line thrown away.", self.speaker.spoken)
        self.type_and_enter("hello")
        self.assertEqual(conn.sent, ["PRIVMSG #test :hello"])

    def test_nothing_typed(self):
        self.signed_in()
        self.frame.commands.handle("/addline")
        self.assertIn("Type a line first.", self.speaker.spoken)


if __name__ == "__main__":
    unittest.main()
