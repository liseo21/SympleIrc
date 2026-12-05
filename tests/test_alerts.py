"""Windows notifications, the taskbar button and the system tray (release 1.6):
ui/alerts.py and the Notifications tab of settings."""

import unittest
from dataclasses import replace
from unittest import mock

import wx
import wx.adv

from support import make_profile

from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui import alerts
from simple_irc.ui.alerts import Tray, describe, who_said
from simple_irc.ui.settings_dialog import SettingsDialog
from test_window import WindowTestCase, settle


class FakeNote:
    """Stands in for wx.adv.NotificationMessage, keeping what would be shown."""

    Timeout_Auto = -1
    shown: list["FakeNote"] = []

    def __init__(self, title, body, parent=None):
        self.title, self.body, self.clicked = title, body, None

    def Bind(self, binder, handler):  # noqa: N802
        self.clicked = handler

    def Show(self, timeout):  # noqa: N802
        FakeNote.shown.append(self)
        return True


class WordsTests(unittest.TestCase):
    def test_who_said(self):
        self.assertEqual(who_said("bob: hi, there"), ("bob", "hi, there"))
        self.assertEqual(who_said("Libera, python, bob: hi"), ("bob", "hi"))
        self.assertEqual(who_said("* bob waves, hello"), ("bob", "waves, hello"))
        self.assertEqual(who_said("python, * bob waves"), ("bob", "waves"))
        self.assertEqual(who_said("Something odd happened"), ("", "Something odd happened"))

    def test_titles(self):
        self.assertEqual(
            describe("bob: apple?", "#test", "Libera", False), ("bob mentioned you in #test", "apple?")
        )
        self.assertEqual(
            describe("Libera, Private message from bob: hi", "bob", "Libera", True),
            ("Private message from bob on Libera", "hi"),
        )
        self.assertEqual(describe("Direct chat from bob: yo", "=bob", "L", False)[0], "Direct chat from bob")


class AlertTestCase(WindowTestCase):
    settings_changes = {"toasts": True}

    def setUp(self):
        super().setUp()
        FakeNote.shown = []
        self.enterContext(mock.patch.object(wx.adv, "NotificationMessage", FakeNote))
        self.conn = self.sign_in()
        FakeNote.shown = []
        self.frame.alerts.last_shown = 0.0

    def private(self, text="hi there", nick="bob"):
        self.conn.handle_line(f":{nick}!u@h PRIVMSG Apple :{text}")
        settle()


class NotificationTests(AlertTestCase):
    def test_a_private_message_says_who_not_what(self):
        self.private("my secret")
        [note] = FakeNote.shown
        self.assertEqual(note.title, "Private message from bob on Local")  # two servers are set up
        self.assertNotIn("secret", note.body)

    def test_the_message_when_chosen(self):
        self.frame.settings = replace(self.frame.settings, toast_message=True)
        self.private("my secret")
        self.assertEqual(FakeNote.shown[0].body, "my secret")

    def test_a_mention_in_a_channel(self):
        self.conn.handle_line(":carol!u@h PRIVMSG #test :apple, look")
        settle()
        self.assertEqual(FakeNote.shown[0].title, "carol mentioned you in #test on Local")

    def test_ordinary_chat_and_other_lines_are_not(self):
        self.conn.handle_line(":carol!u@h PRIVMSG #test :just chatting")
        self.conn.handle_line(":carol!u@h INVITE Apple #secret")
        settle()
        self.assertEqual(FakeNote.shown, [])

    def test_nothing_when_in_front(self):
        with mock.patch.object(self.frame.alerts, "in_front", return_value=True):
            self.private()
        self.assertEqual(FakeNote.shown, [])

    def test_off_means_off(self):
        self.frame.settings = replace(self.frame.settings, toasts=False)
        self.private()
        self.assertEqual(FakeNote.shown, [])

    def test_a_burst_becomes_one(self):
        self.private("one")
        self.private("two", nick="carol")
        self.private("three", nick="dave")
        self.assertEqual(len(FakeNote.shown), 1, "only one in NOTIFY_GAP seconds")
        self.assertEqual(len(self.frame.alerts.waiting), 2)
        self.frame.alerts.timer.Stop()  # pyright: ignore[reportOptionalMemberAccess]
        self.frame.alerts.flush()
        self.assertEqual(FakeNote.shown[-1].title, "2 new messages")
        self.assertIn("Private message from dave", FakeNote.shown[-1].body)

    def test_choosing_it_goes_there(self):
        self.private()
        self.conn.switch_to("#test")
        FakeNote.shown[0].clicked(None)  # pyright: ignore[reportOptionalCall]
        settle()
        self.assertEqual(self.conn.channel, "bob")
        self.assertEqual(self.speaker.spoken[-1], "Now talking in Local, bob.")

    def test_flashing(self):
        self.frame.settings = replace(self.frame.settings, toasts=False, flash_taskbar=True)
        with (
            mock.patch.object(self.frame, "IsShown", return_value=True),
            mock.patch.object(self.frame, "IsActive", return_value=False),
            mock.patch.object(self.frame, "RequestUserAttention") as flash,
        ):
            self.private()
        flash.assert_called_once()
        self.assertEqual(FakeNote.shown, [])


class TrayTests(WindowTestCase):
    def tearDown(self):
        self.frame.alerts.quitting = True  # so closing really closes
        super().tearDown()

    def test_no_tray_closes(self):
        self.assertIsNone(self.frame.alerts.tray)
        event = wx.CloseEvent(wx.wxEVT_CLOSE_WINDOW)
        event.SetCanVeto(True)
        self.assertFalse(self.frame.alerts.closing(event))

    def test_closing_keeps_it_in_the_tray_and_quit_closes(self):
        self.frame.settings = replace(self.frame.settings, tray=True)
        self.frame.alerts.apply_setting()
        self.assertIsInstance(self.frame.alerts.tray, Tray)
        menu = self.frame.alerts.tray.CreatePopupMenu()  # pyright: ignore[reportOptionalMemberAccess]
        self.assertEqual([i.GetItemLabel() for i in menu.GetMenuItems()], ["&Show the window", "&Quit"])
        menu.Destroy()
        self.frame.Show()
        self.frame.Close()
        settle()
        self.assertFalse(self.frame.IsShown(), "hidden, not closed")
        self.assertIn("still running in the system tray", self.speaker.spoken[-1])
        self.frame.alerts.bring_back()
        self.assertTrue(self.frame.IsShown())
        self.frame.commands.handle("/quit")
        settle()
        self.assertIsNone(self.frame.alerts.tray)
        self.closed = True

    def test_switching_the_tray_off(self):
        self.frame.settings = replace(self.frame.settings, tray=True)
        self.frame.alerts.apply_setting()
        self.frame.settings = replace(self.frame.settings, tray=False)
        self.frame.alerts.apply_setting()
        self.assertIsNone(self.frame.alerts.tray)


class NotificationsTabTests(unittest.TestCase):
    def test_the_tab(self):
        settings = replace(DEFAULT_SETTINGS, servers=(make_profile(),))
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        boxes = (dialog.toasts_box, dialog.toast_message_box, dialog.flash_box, dialog.tray_box)
        self.assertFalse(any(box.GetValue() for box in boxes), "all off at first")
        self.assertFalse(dialog.toast_message_box.IsEnabled(), "only with notifications on")
        dialog.toasts_box.SetValue(True)
        dialog.on_toasts_toggle(None)
        self.assertTrue(dialog.toast_message_box.IsEnabled())
        for box in boxes:
            box.SetValue(True)
        chosen = dialog.get_settings()
        self.assertTrue(all((chosen.toasts, chosen.toast_message, chosen.flash_taskbar, chosen.tray)))

    def test_the_gap(self):
        self.assertEqual(alerts.NOTIFY_GAP, 5.0)


if __name__ == "__main__":
    unittest.main()
