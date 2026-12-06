"""Who someone is, in a window (release 2.4): network/whois_info.py,
ui/whois_window.py, Control+I and /info."""

import unittest
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)
from support import FakeFrame, make_connection, registered

from simple_irc.network.whois_info import WhoisInfo
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.whois_window import WhoisDialog
from test_people import PeopleTestCase
from test_window import WindowTestCase, check_labels, press, settle

REPLY = [
    ":srv 311 Apple bob ~bob example.org * :Bob Smith",
    ":srv 312 Apple bob irc.example.net :A server",
    ":srv 317 Apple bob 300 1700000000 :seconds idle, signon time",
    ":srv 319 Apple bob :@#test +#other",
    ":srv 330 Apple bob bobby :is logged in as",
    ":srv 671 Apple bob :is using a secure connection",
    ":srv 301 Apple bob :Gone fishing",
    ":srv 318 Apple bob :End of /WHOIS list.",
]


def answer(conn, lines=REPLY):
    for line in lines:
        conn.handle_line(line)


class LinesTests(unittest.TestCase):
    def test_everything(self):
        info = WhoisInfo(
            "bob", "~bob@example.org", "Bob Smith", "irc.example.net", True, 300,
            ["#test", "#other"], "bobby", "Gone fishing", True,
        )  # fmt: skip
        self.assertEqual(
            info.lines(["#TEST"]),
            [
                "Nickname: bob",
                "Real name: Bob Smith",
                "Signed in as: bobby",
                "Channels you share: #test",
                "Also in: #other",
                "Idle: 5 minutes",
                "Away: Gone fishing",
                "Secure connection: yes",
                "A server operator",
                "Address: ~bob@example.org",
                "Server: irc.example.net",
            ],
        )

    def test_little_known(self):
        self.assertEqual(
            WhoisInfo("bob").lines([]),
            [
                "Nickname: bob",
                "Signed in: not that the server says",
                "Channels you share: none",
                "Away: no",
                "Secure connection: not that the server says",
            ],
        )


class GatheringTests(unittest.TestCase):
    def test_asked_for_the_window(self):
        conn = registered(make_connection())
        conn.whois_window.add("bob")
        answer(conn)
        [info] = conn.frame.whois_shown  # pyright: ignore[reportAttributeAccessIssue]
        self.assertEqual(
            (info.nick, info.real_name, info.account, info.away),
            ("bob", "Bob Smith", "bobby", "Gone fishing"),
        )
        self.assertEqual((info.idle, info.channels, info.secure), (300, ["#test", "#other"], True))
        self.assertEqual(conn.frame.messages, [], "not said in the messages too")
        self.assertEqual(conn.whois_window, set())

    def test_whois_is_said_as_before(self):
        conn = registered(make_connection())
        answer(conn)
        self.assertFalse(getattr(conn.frame, "whois_shown", []))
        self.assertTrue(conn.frame.last().text.startswith("bob: ~bob@example.org, real name Bob Smith"))

    def test_whois_in_the_window_if_chosen(self):
        conn = registered(make_connection(FakeFrame(whois_window=True)))
        answer(conn)
        self.assertEqual(len(conn.frame.whois_shown), 1)  # pyright: ignore[reportAttributeAccessIssue]

    def test_nobody_by_that_name(self):
        conn = registered(make_connection())
        conn.whois_window.add("nobody")
        answer(conn, [":srv 401 Apple nobody :No such nick", ":srv 318 Apple nobody :End of /WHOIS list."])
        self.assertFalse(getattr(conn.frame, "whois_shown", []))
        self.assertEqual(conn.whois_window, set())


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.dialog = WhoisDialog(None, WhoisInfo("bob", real_name="Bob Smith"), [])
        self.addCleanup(self.dialog.Destroy)

    def test_labels_and_lines(self):
        check_labels(self, self.dialog)
        self.assertEqual(self.dialog.GetTitle(), "Who is bob")
        self.assertEqual(self.dialog.facts.GetString(1), "Real name: Bob Smith")
        self.assertEqual(self.dialog.facts.GetSelection(), 0)

    def test_each_button(self):
        commands = []
        with mock.patch.object(wx.Dialog, "EndModal"):
            for button in self.dialog.buttons:
                press(button)
                commands.append(self.dialog.chosen)
        self.assertEqual(commands, ["/query bob", "/version bob", "/notify add bob", "/ignore bob"])


class CommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.press_in_window = "&Ignore"

    def show_modal(self, dialog):
        if isinstance(dialog, WhoisDialog):
            self.shown.append("WhoisDialog")
            for button in dialog.buttons:
                if button.GetLabel() == self.press_in_window:
                    press(button)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_info_with_a_name(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/info bob")
        self.assertEqual(conn.sent, ["WHOIS bob"])
        answer(conn)
        settle()
        self.assertIn("WhoisDialog", self.shown)
        self.assertIn("bob", self.frame.settings.ignored, "Ignore was pressed")

    def test_control_i_asks_whose_name(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.input_box.SetValue("half typed")
        self.frame.shortcuts.run("/info")
        self.assertIn("TextEntryDialog", self.shown)
        self.assertEqual(conn.sent, ["WHOIS script"], "the box answered 'script alias'")
        self.assertEqual(self.frame.input_box.GetValue(), "half typed", "the typing box is left alone")

    def test_not_connected(self):
        self.frame.commands.handle("/info bob")
        settle()
        self.assertIn("Not connected right now.", self.speaker.spoken)

    def test_the_key_and_the_setting(self):
        self.assertIn(("Ctrl+I", "/info", ""), DEFAULT_KEYS)
        self.assertFalse(self.frame.settings.whois_window, "off at first")


class PeopleListTests(PeopleTestCase):
    def test_control_i_on_a_name(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.choose("carol, voice")
        with mock.patch.object(wx.Window, "FindFocus", return_value=self.frame.people_list):
            self.frame.shortcuts.run("/info")
        self.assertEqual(conn.sent, ["WHOIS carol"])
        self.assertNotIn("TextEntryDialog", self.shown)

    def test_the_menu(self):
        self.sign_in()
        menu = self.frame.people.menu()
        labels = [item.GetItemLabel() for item in menu.GetMenuItems()]
        menu.Destroy()
        self.assertIn("&Show who they are in a window\tCtrl+I", labels)


if __name__ == "__main__":
    unittest.main()
