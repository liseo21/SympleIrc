"""Releases 8.1 to 8.3: your own word fixes in what you send (/autofix), a capital letter to
start each message (capital_start), and asking before closing with something not sent yet
(ask_close)."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import DEFAULT_SETTINGS, settings_from_data
from simple_irc.ui import close_check
from simple_irc.ui.autofix_capital import capital_first
from test_window import WindowTestCase, settle


class SendingTests(WindowTestCase):
    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def test_autofix(self):
        conn = self.sign_in()
        self.frame.commands.handle("/autofix")
        self.assertIn("You have no fixes", self.speaker.spoken[-1])
        self.frame.commands.handle("/autofix teh = the")
        self.assertIn("teh is now fixed to the", self.speaker.spoken[-1])
        self.assertEqual(self.saved[-1].auto_fixes, (("teh", "the"),))
        conn.sent.clear()
        self.enter("Teh cat and teh dog, not tehran")
        self.assertEqual(conn.sent, ["PRIVMSG #test :The cat and the dog, not tehran"])
        self.frame.commands.handle("/autofix")
        self.assertIn("1 fixed in what you send: teh to the.", self.speaker.spoken[-1])
        self.frame.commands.handle("/autofix teh =")
        self.assertIn("Usage: /autofix", self.speaker.spoken[-1])
        self.frame.commands.handle("/autofix remove teh")
        self.assertIn("teh is no longer fixed", self.speaker.spoken[-1])
        self.frame.commands.handle("/autofix remove teh")
        self.assertIn("not on the list", self.speaker.spoken[-1])
        loaded = settings_from_data({"auto_fixes": [["a", "b"], 5, ["x"]]}, [])
        self.assertEqual(loaded.auto_fixes, (("a", "b"),))

    def test_capital(self):
        self.assertEqual(capital_first("hello all"), "Hello all")
        self.assertEqual(capital_first("https://example.com nice"), "https://example.com nice")
        self.assertEqual(capital_first("www.example.com"), "www.example.com")
        self.assertEqual(capital_first("123 go"), "123 go")
        self.assertFalse(DEFAULT_SETTINGS.capital_start)
        conn = self.sign_in()
        conn.sent.clear()
        self.enter("hello all")
        self.assertEqual(conn.sent, ["PRIVMSG #test :hello all"])  # off at first
        self.frame.settings = replace(self.frame.settings, capital_start=True)
        conn.sent.clear()
        self.enter("hello all")
        self.assertEqual(conn.sent, ["PRIVMSG #test :Hello all"])


class CloseTests(WindowTestCase):
    settings_changes = {"ask_close": True}

    def close_event(self):
        event = wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW)
        event.SetCanVeto(True)
        return event

    def test_nothing_unsent_closes(self):
        self.sign_in()
        self.frame.input_box.SetValue("")
        with mock.patch.object(wx, "MessageBox") as box:
            self.assertTrue(close_check.may_close(self.frame, self.close_event()))
        box.assert_not_called()

    def test_asks_and_stays(self):
        self.sign_in()
        self.frame.input_box.SetValue("half typed")
        self.frame.commands.waiting.text = "waiting"
        event = self.close_event()
        with mock.patch.object(wx, "MessageBox", return_value=wx.NO) as box:
            self.assertFalse(close_check.may_close(self.frame, event))
        self.assertIn("words in the typing box and a message waiting to be sent", box.call_args.args[0])
        self.assertTrue(event.GetVeto())
        self.assertEqual(self.speaker.spoken[-1], "Not closed.")
        with mock.patch.object(wx, "MessageBox", return_value=wx.YES):
            self.assertTrue(close_check.may_close(self.frame, self.close_event()))
        self.frame.commands.waiting.text = ""

    def test_off_never_asks(self):
        self.sign_in()
        self.frame.input_box.SetValue("half typed")
        self.frame.settings = replace(self.frame.settings, ask_close=False)
        with mock.patch.object(wx, "MessageBox") as box:
            self.assertTrue(close_check.may_close(self.frame, self.close_event()))
        box.assert_not_called()
