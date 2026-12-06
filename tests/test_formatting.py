"""Reading colours and formatting (release 2.12): read_codes, the Speech tab's
choice, and Control+B (/bold) and Control+G (/colour) in the typing box."""

import unittest
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)
from support import FakeFrame, make_connection, registered

from simple_irc.protocol.irc_protocol import read_codes, strip_codes
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class ReadingTests(unittest.TestCase):
    def test_said_in_words(self):
        cases = {
            "this is \x02important\x02 ok": "this is [bold: important] ok",
            "\x034,8warning\x03 and \x1fline\x0f": "[red on yellow: warning] and [underlined: line]",
            "\x02bold \x1dboth\x1d\x02 plain": "[bold: bold] [bold, italic: both] plain",
            "\x0312blue": "[light blue: blue]",
            "\x04ff0000hex\x04 colour": "[a colour: hex] colour",
            "a\x0399b": "ab",  # 99 is the default colour
            "\x02 \x02spaces": " spaces",
            "plain ‮evil": "plain evil",  # hidden characters still go
        }
        for raw, said in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(read_codes(raw), said)

    def test_same_letters_as_leaving_it_out(self):
        raw = "\x02\x034,1hi\x0f there \x1fyou\x1f"
        self.assertEqual(strip_codes(raw), "hi there you")

    def test_off_as_before(self):
        conn = registered(make_connection(FakeFrame()))
        conn.handle_line(":bob!u@h PRIVMSG #test :this is \x02important\x02")
        self.assertTrue(conn.frame.messages[-1].text.endswith("this is important"))

    def test_on(self):
        conn = registered(make_connection(FakeFrame(read_formatting=True)))
        conn.handle_line(":bob!u@h PRIVMSG #test :this is \x02important\x02")
        self.assertTrue(conn.frame.messages[-1].text.endswith("this is [bold: important]"))

    def test_the_keys(self):
        self.assertIn(("Ctrl+B", "/bold", ""), DEFAULT_KEYS)
        self.assertIn(("Ctrl+G", "/colour", ""), DEFAULT_KEYS)


class WritingTests(WindowTestCase):
    def test_bold_on_and_off(self):
        conn = self.sign_in()
        box = self.frame.input_box
        box.SetValue("this is ")
        box.SetInsertionPointEnd()
        self.frame.shortcuts.run("/bold")
        box.WriteText("big")
        self.frame.shortcuts.run("/bold")
        self.assertEqual(self.speaker.spoken[-2:], ["Bold on.", "Bold off."])
        self.assertEqual(box.GetValue(), "this is \x02big\x02")
        conn.sent.clear()
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.assertEqual(conn.sent, ["PRIVMSG #test :this is \x02big\x02"], "others see it bold")

    def test_colour_by_name_and_from_the_list(self):
        box = self.frame.input_box
        box.SetValue("")
        self.frame.commands.handle("/colour red")
        self.assertEqual(box.GetValue(), "\x0304")
        self.assertIn("Red starts.", self.speaker.spoken)
        self.frame.commands.handle("/colour off")
        self.assertEqual(box.GetValue(), "\x0304\x03")
        self.frame.commands.handle("/colour mauve")
        self.assertIn("Choose a colour", self.speaker.spoken[-1])

        def pick_blue(dialog):
            if isinstance(dialog, wx.SingleChoiceDialog):
                dialog.SetSelection(1 + 12)  # after "End the colour": light blue
                return wx.ID_OK
            return wx.ID_CANCEL

        box.SetValue("")
        with mock.patch.object(self, "show_modal", side_effect=pick_blue):
            self.frame.shortcuts.run("/colour")
        self.assertEqual(box.GetValue(), "\x0312")
        self.assertIn("Light blue starts.", self.speaker.spoken)

    def test_cancelling_the_list(self):
        box = self.frame.input_box
        box.SetValue("hi")
        self.frame.shortcuts.run("/colour")
        self.assertEqual(box.GetValue(), "hi")


if __name__ == "__main__":
    unittest.main()
