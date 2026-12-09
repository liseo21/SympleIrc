"""Releases 3.19 to 3.21: "(bot)" after a bot's name, the channel a private
message is about, and notes and finding in saved messages."""

import unittest
from unittest import mock

import wx

from support import FakeFrame, make_connection, registered

from simple_irc.settings import saved_messages
from simple_irc.settings.saved_messages import SavedMessage
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui.saved_window import SavedDialog, list_line, matches
from test_window import WindowTestCase, press


def connected(**settings):
    conn = make_connection(FakeFrame(**settings))
    registered(conn, ("#test",))
    conn.channel = "#test"
    return conn


def said(conn):
    return [m.text for m in conn.frame.messages]


class OffAtFirstTests(unittest.TestCase):
    def test_both_settings_are_off(self):
        self.assertFalse(DEFAULT_SETTINGS.mark_bots)
        self.assertFalse(DEFAULT_SETTINGS.channel_context)


# ---- 3.19: bots ------------------------------------------------------------------------------


class BotTests(unittest.TestCase):
    def test_off_reads_as_before(self):
        conn = connected()
        conn.handle_line("@bot :helper!u@h PRIVMSG #test :Hello, I am a bot")
        self.assertEqual(said(conn), ["helper: Hello, I am a bot"])
        self.assertTrue(conn.members.is_bot("helper"), "kept, for when you switch it on")

    def test_marked_in_messages_notices_and_actions(self):
        conn = connected(mark_bots=True)
        conn.handle_line("@bot :helper!u@h PRIVMSG #test :Hello")
        conn.handle_line(":helper!u@h PRIVMSG #test :\x01ACTION waves\x01")
        conn.handle_line("@draft/bot :news!u@h NOTICE Apple :Headlines")
        conn.handle_line(":bob!u@h PRIVMSG #test :I am not")
        self.assertEqual(
            said(conn),
            [
                "helper (bot): Hello",
                "* helper (bot) waves",
                "Notice from news (bot): Headlines",
                "bob: I am not",
            ],
        )

    def test_from_who(self):
        conn = connected(mark_bots=True)
        conn.handle_line(":srv 005 Apple BOT=B PREFIX=(ov)@+ :are supported")
        conn.handle_line(":srv 353 Apple = #test :Apple helper bob")
        conn.sent.clear()
        conn.handle_line(":srv 366 Apple #test :End")
        self.assertEqual(conn.sent, ["WHO #test"])
        conn.handle_line(":srv 352 Apple #test u h srv helper HB :0 Helper")
        conn.handle_line(":srv 352 Apple #test u h srv bob H :0 Bob")
        self.assertTrue(conn.members.is_bot("helper"))
        self.assertFalse(conn.members.is_bot("bob"))

    def test_no_who_without_a_reason(self):
        conn = connected()
        conn.handle_line(":srv 005 Apple BOT=B :are supported")
        conn.handle_line(":srv 353 Apple = #test :Apple helper")
        conn.sent.clear()
        conn.handle_line(":srv 366 Apple #test :End")
        self.assertEqual(conn.sent, [])


class BotPeopleListTests(WindowTestCase):
    settings_changes = {"people_list": True, "mark_bots": True}

    def test_shown_in_the_people_list(self):
        conn = self.sign_in()
        conn.handle_line(":srv 353 Apple = #test :Apple helper")
        conn.handle_line(":srv 366 Apple #test :End")
        conn.handle_line("@bot :helper!u@h PRIVMSG #test :Hello")
        self.frame.people.refresh(force=True)
        self.assertIn("helper, bot", self.frame.people.shown)


# ---- 3.20: the channel a private message is about -------------------------------------------


class ContextTests(unittest.TestCase):
    LINE = "@+draft/channel-context=#python :bob!u@h PRIVMSG Apple :Did you see that?"

    def test_off_reads_as_before(self):
        conn = connected()
        conn.handle_line(self.LINE)
        self.assertEqual(said(conn), ["Private message from bob: Did you see that?"])

    def test_on_says_the_channel(self):
        conn = connected(channel_context=True)
        conn.handle_line(self.LINE)
        conn.handle_line("@+channel-context=#rust :bob!u@h PRIVMSG Apple :\x01ACTION nods\x01")
        conn.handle_line("@+draft/channel-context=notachannel :bob!u@h PRIVMSG Apple :hi")
        conn.handle_line("@+draft/channel-context=#python :bob!u@h PRIVMSG #test :not private")
        self.assertEqual(
            said(conn),
            [
                "Private message from bob, about #python: Did you see that?",
                "Private message from * bob, about #rust nods",
                "Private message from bob: hi",
                "bob: not private",
            ],
        )

    def test_with_a_bot(self):
        conn = connected(channel_context=True, mark_bots=True)
        conn.handle_line("@bot;+draft/channel-context=#python :helper!u@h PRIVMSG Apple :Your reminder")
        self.assertEqual(said(conn), ["Private message from helper (bot), about #python: Your reminder"])


# ---- 3.21: notes and finding in saved messages ------------------------------------------------


class NoteWordsTests(unittest.TestCase):
    def test_the_note_is_read_with_it(self):
        self.assertEqual(
            list_line(SavedMessage("hi", "#a", "today", "ask bob")), "hi, note: ask bob, in #a, saved today"
        )

    def test_matches(self):
        item = SavedMessage("bob: the meeting is at 3", "Libera, #work", "", "important")
        for words, expected in (("", True), ("MEETING", True), ("work important", True), ("lunch", False)):
            self.assertEqual(matches(item, words), expected, words)


class SavedNoteWindowTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        saved_messages.store(
            [SavedMessage("bob: lunch at noon", "#a"), SavedMessage("ann: meeting at 3", "#b")]
        )

    def show_modal(self, dialog):
        if isinstance(dialog, SavedDialog):
            self.in_dialog(dialog)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def lines_of(self, dialog):
        return [dialog.saved_list.GetString(i) for i in range(dialog.saved_list.GetCount())]

    def test_a_note_is_kept(self):
        def in_dialog(dialog):
            self.assertEqual(dialog.saved_list.GetSelection(), 0)
            with mock.patch.object(dialog, "ask_note", return_value="  ask   about room "):
                press(dialog.note_button)
            self.assertEqual(self.lines_of(dialog)[0], "ann: meeting at 3, note: ask about room, in #b")
            with mock.patch.object(dialog, "ask_note", return_value=None):
                press(dialog.note_button)  # cancelled: no change

        self.in_dialog = in_dialog
        self.frame.commands.handle("/saved")
        self.assertEqual([item.note for item in saved_messages.load()], ["", "ask about room"])

    def test_find_then_copy_and_remove(self):
        def in_dialog(dialog):
            dialog.find_box.SetValue("lunch")
            self.assertEqual(self.lines_of(dialog), ["bob: lunch at noon, in #a"])
            press(dialog.remove_button)
            self.assertEqual(self.lines_of(dialog), [])
            press(dialog.copy_button)  # nothing shown: nothing happens
            dialog.find_box.SetValue("")
            self.assertEqual(self.lines_of(dialog), ["ann: meeting at 3, in #b"])
            press(dialog.copy_button)

        self.in_dialog = in_dialog
        self.frame.commands.handle("/saved")
        self.assertEqual([item.text for item in saved_messages.load()], ["ann: meeting at 3"])
        self.assertEqual(self.copied, ["ann: meeting at 3"])


if __name__ == "__main__":
    unittest.main()
