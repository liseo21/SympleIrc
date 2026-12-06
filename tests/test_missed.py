"""What you missed (release 2.5): ui/missed.py, Control+M, /missed, and the
summary when you come back."""

import unittest
from datetime import datetime, timedelta

import wx

import support  # noqa: F401  (finds the program)
from support import make_connection, registered

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.missed import MissedDialog, MissedLine, summary
from test_window import WindowTestCase, check_labels, press, settle

NOW = datetime(2026, 12, 6, 15, 0)


def line(shown, place, minutes=0):
    return MissedLine(shown, NOW - timedelta(minutes=minutes), "loc1", "Local", place)


class WordsTests(unittest.TestCase):
    def test_how_each_reads(self):
        mention = line("#python, bob: Apple, are you there?", "#python", 3)
        self.assertEqual(mention.describe(NOW, False), "bob in #python, 3 minutes ago: Apple, are you there?")
        private = line("Private message from carol: hi", "carol")
        self.assertEqual(private.describe(NOW, False), "carol, privately, just now: hi")
        self.assertEqual(private.describe(NOW, True), "carol, privately on Local, just now: hi")
        action = line("* dave waves at Apple", "#python", 120)
        self.assertEqual(action.describe(NOW, False), "dave in #python, 2 hours ago: waves at Apple")

    def test_summary(self):
        self.assertEqual(summary([]), "")
        self.assertEqual(summary([line("a: b", "#x")]), "1 mention")
        self.assertEqual(
            summary([line("a: b", "#x"), line("a: b", "#x"), line("a: b", "bob")]),
            "2 mentions and 1 private message",
        )

    def test_the_window(self):
        dialog = MissedDialog(None, [line("bob: one", "#x", 5), line("bob: two", "#x")], False)
        self.addCleanup(dialog.Destroy)
        check_labels(self, dialog)
        self.assertEqual(dialog.list_label.GetLabel(), "&Missed, newest first: 2 mentions")
        self.assertIn("two", dialog.list.GetString(0), "newest first")
        dialog.clear()
        self.assertEqual(dialog.list_label.GetLabel(), "&Missed: nothing")
        self.assertFalse(dialog.go_button.IsEnabled())

    def test_away_and_back_reach_the_window(self):
        conn = registered(make_connection())
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        self.assertEqual(conn.frame.away_changes, [True, False])  # pyright: ignore[reportAttributeAccessIssue]


class MissedTestCase(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.choose_line = 0
        self.press_clear = False

    def show_modal(self, dialog):
        if isinstance(dialog, MissedDialog):
            self.shown.append("MissedDialog")
            if self.press_clear:
                press(dialog.clear_button)
                return wx.ID_CANCEL
            if dialog.list.GetCount():
                dialog.list.SetSelection(self.choose_line)
                dialog.go()
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def sign_in(self):
        conn = super().sign_in()
        settle()
        self.frame.missed.lines.clear()  # signing in already mentions you
        return conn

    def mention_and_private(self, conn):
        conn.handle_line(":bob!u@h PRIVMSG #test :Apple, are you there?")
        conn.handle_line(":carol!u@h PRIVMSG Apple :hi there")
        settle()


class MissedTests(MissedTestCase):
    def test_kept(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :nothing about you")
        self.mention_and_private(conn)
        lines = self.frame.missed.lines
        self.assertEqual([m.place for m in lines], ["#test", "carol"], "only mentions and private messages")

    def test_going_to_a_line(self):
        conn = self.sign_in()
        self.mention_and_private(conn)
        conn.handle_line(":dave!u@h PRIVMSG #test :later chat")
        settle()
        self.choose_line = 1  # the older one: bob's mention
        self.frame.commands.handle("/missed")
        settle()
        messages = self.frame.messages
        self.assertIn("Apple, are you there?", messages.GetString(messages.GetSelection()))
        self.assertEqual(conn.channel, "#test")

    def test_clearing(self):
        conn = self.sign_in()
        self.mention_and_private(conn)
        self.press_clear = True
        self.frame.commands.handle("/missed")
        self.assertEqual(self.frame.missed.lines, [])

    def test_the_key_and_the_menu(self):
        self.assertIn(("Ctrl+M", "/missed", ""), DEFAULT_KEYS)
        self.assertIn("/missed", self.frame.menu_commands.values())
        self.frame.shortcuts.run("/missed")
        self.assertIn("MissedDialog", self.shown)

    def test_no_summary_unless_chosen(self):
        conn = self.sign_in()
        self.assertFalse(self.frame.settings.missed_summary, "off at first")
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        self.mention_and_private(conn)
        conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        settle()
        self.assertNotIn("While you were away", " ".join(self.speaker.spoken))


class SummaryTests(MissedTestCase):
    settings_changes = {"missed_summary": True}

    def test_coming_back(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :Apple: before you went")
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        self.mention_and_private(conn)
        conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        settle()
        self.assertIn(
            "While you were away: 1 mention and 1 private message. Control M to read them.",
            self.speaker.spoken,
        )

    def test_nothing_missed_says_nothing(self):
        conn = self.sign_in()
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        settle()
        self.assertNotIn("While you were away", " ".join(self.speaker.spoken))


if __name__ == "__main__":
    unittest.main()
