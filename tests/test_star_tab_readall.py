"""Releases 3.76 to 3.78: /me said without the star, Tab finishing commands,
and marking everything read (/readall)."""

from dataclasses import replace

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui.typing_helpers import command_names
from test_window import WindowTestCase, settle


class StarTests(WindowTestCase):
    def test_said_without_the_star(self):
        frame = self.frame
        self.assertFalse(DEFAULT_SETTINGS.actions_without_star)
        self.assertEqual(frame.spoken("* bob waves"), "* bob waves", "off: as before")
        frame.settings = replace(frame.settings, actions_without_star=True)
        self.assertEqual(frame.spoken("* bob waves"), "bob waves")
        self.assertEqual(frame.spoken("Local, #test, * bob waves"), "Local, #test, bob waves")
        self.assertEqual(frame.spoken("bob: * not an action"), "bob: * not an action")
        self.assertEqual(frame.spoken("a * b"), "a * b")


class TabCommandTests(WindowTestCase):
    def tab(self):
        box = self.frame.input_box
        event = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        event.SetKeyCode(wx.WXK_TAB)
        event.SetEventObject(box)
        box.GetEventHandler().ProcessEvent(event)
        settle()
        return box.GetValue()

    def test_commands(self):
        self.sign_in()
        box = self.frame.input_box
        self.assertFalse(DEFAULT_SETTINGS.tab_commands)
        box.SetValue("/joi")
        box.SetInsertionPointEnd()
        self.assertEqual(self.tab(), "/joi", "off: commands are not finished")
        self.frame.settings = replace(self.frame.settings, tab_commands=True)
        self.assertEqual(self.tab(), "/join ")
        self.assertEqual(self.speaker.spoken[-1], "/join, 1 of 3")
        self.assertEqual(self.tab(), "/joined ", "Tab again: the next one")
        self.assertEqual(self.tab(), "/jointhis ", "and the one after")
        box.SetValue("/zzz")
        box.SetInsertionPointEnd()
        self.assertEqual(self.tab(), "/zzz")
        self.assertEqual(self.speaker.spoken[-1], "No command starts with /zzz.")
        box.SetValue("/msg bo")
        box.SetInsertionPointEnd()
        self.assertTrue(self.tab().startswith("/msg bob"), "a name after a command still finishes")

    def test_names(self):
        names = command_names()
        self.assertIn("join", names)
        self.assertIn("readall", names)
        self.assertEqual(names, sorted(names))


class ReadAllTests(WindowTestCase):
    def test_read_all(self):
        self.frame.commands.handle("/readall")
        self.assertEqual(self.speaker.spoken[-1], "Nothing is unread.")
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        conn.switch_to("#test")
        conn.handle_line(":carol!u@h PRIVMSG #other :hello")
        conn.handle_line(":dave!u@h PRIVMSG Apple :psst")
        conn.switch_to("#test")
        settle()
        self.assertTrue(conn.unread)
        self.frame.commands.handle("/readall")
        self.assertEqual(self.speaker.spoken[-1], f"Marked {2} places read.")
        self.assertEqual(conn.unread, {})
        self.assertEqual(conn.unread_lines, {})

    def test_key(self):
        self.assertIn(("Alt+Shift+R", "/readall", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+R"))
