"""Releases 3.12 to 3.14: the server's warnings and notes (server_notes.py), following
a channel the server renames (channel_rename.py), and saved messages
(saved_messages.py, saved_window.py)."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

import wx

import support
from support import FakeFrame, make_connection, make_profile, registered

from simple_irc.network.server_notes import describe
from simple_irc.settings import saved_messages
from simple_irc.settings.backup import FILES
from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.saved_messages import MAX_SAVED, SavedMessage
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, with_channel_renamed
from simple_irc.ui.saved_window import SavedDialog, list_line, short
from test_window import WindowTestCase, press, settle

RENAME_CAP = "draft/channel-rename"


def connected(**settings):
    conn = make_connection(FakeFrame(**settings))
    registered(conn, ("#test", "#other"))
    conn.channel = "#test"
    return conn


# ---- 3.12: warnings and notes ---------------------------------------------------------


class DescribeTests(unittest.TestCase):
    def test_each_kind(self):
        self.assertEqual(
            describe("FAIL", ("NICK", "NICKNAME_RESERVED", "That nickname is reserved")),
            "The server could not do NICK: That nickname is reserved.",
        )
        self.assertEqual(
            describe("WARN", ("*", "ACCOUNT_REQUIRED", "You will need an account soon!")),
            "Server warning: You will need an account soon!",
        )
        self.assertEqual(
            describe("NOTE", ("rename", "SOMETHING", "#a", "Done.")), "Server note about RENAME: Done."
        )
        self.assertEqual(
            describe("FAIL", ("*", "ACCOUNT_REQUIRED")), "The server could not do that: account required."
        )
        self.assertEqual(describe("NOTE", ("*",)), "Server note: no reason given.")


class NoteTests(unittest.TestCase):
    def test_off_says_nothing_as_before(self):
        conn = connected()
        for line in (":srv FAIL NICK RESERVED :No", ":srv WARN * X :Careful", ":srv NOTE * Y :Hello"):
            conn.handle_line(line)
        self.assertEqual(conn.frame.messages, [])

    def test_on_says_each(self):
        conn = connected(server_notes=True)
        conn.handle_line(":srv FAIL NICK NICKNAME_RESERVED :That nickname is reserved")
        conn.handle_line(":srv WARN * ACCOUNT_REQUIRED :You will need an account soon")
        conn.handle_line(":srv NOTE * OPER_MESSAGE :Restarting in ten minutes")
        self.assertEqual(
            [m.text for m in conn.frame.messages],
            [
                "The server could not do NICK: That nickname is reserved.",
                "Server warning: You will need an account soon.",
                "Server note: Restarting in ten minutes.",
            ],
        )
        self.assertTrue(all(m.speak for m in conn.frame.messages))

    def test_a_failed_delete_is_said_once(self):
        conn = connected(server_notes=True, redaction=True)
        conn.handle_line(":srv FAIL REDACT REDACT_FORBIDDEN #test d1 :You cannot delete that")
        self.assertEqual(
            [m.text for m in conn.frame.messages],
            ["The message could not be deleted: You cannot delete that"],
        )


# ---- 3.13: channel renames ------------------------------------------------------------


class RenameTests(unittest.TestCase):
    def test_asked_for_only_when_on(self):
        for on, expected in ((False, "CAP REQ :batch"), (True, f"CAP REQ :batch {RENAME_CAP}")):
            conn = make_connection(FakeFrame(channel_renames=on))
            conn.caps.start()
            conn.handle_line(f":srv CAP * LS :batch {RENAME_CAP}")
            self.assertEqual(conn.sent[-1], expected)

    def test_switched_on_while_connected(self):
        conn = connected(channel_renames=True)
        conn.caps.offered = {RENAME_CAP: ""}
        conn.caps.apply_settings()
        self.assertEqual(conn.sent[-1], f"CAP REQ :{RENAME_CAP}")

    def test_everything_moves_to_the_new_name(self):
        conn = connected(channel_renames=True)
        conn.handle_line(":srv 353 Apple = #test :Apple @bob")
        conn.handle_line(":srv 366 Apple #test :End")
        conn.channel_settings.topics["#test"] = "tea"
        conn.frame.active = None
        conn.note_unread("#test", False, "bob: hi")
        conn.handle_line(":srv RENAME #test #tea :Better name")
        self.assertEqual(conn.joined, ["#tea", "#other"])
        self.assertEqual(conn.channel, "#tea")
        self.assertIn("#tea", conn.members.channels)
        self.assertNotIn("#test", conn.members.channels)
        self.assertEqual(conn.channel_settings.topics, {"#tea": "tea"})
        self.assertIn("#tea", conn.unread)
        self.assertEqual(conn.frame.renamed, [("#test", "#tea")])
        self.assertEqual(conn.frame.last().text, "#test is now called #tea, because: Better name.")

    def test_a_channel_you_are_not_in_is_left_alone(self):
        conn = connected(channel_renames=True)
        conn.handle_line(":srv RENAME #elsewhere #new :x")
        self.assertEqual(conn.frame.messages, [])
        self.assertFalse(hasattr(conn.frame, "renamed"))

    def test_saved_choices_follow(self):
        profile = make_profile(id="s1", channels="#test secret, #other")
        settings = replace(
            DEFAULT_SETTINGS,
            servers=(profile,),
            place_speech=(("s1", "#test", "mentions"), ("s2", "#test", "off")),
            place_sounds=(("s1", "#test", "off"),),
            channel_noise=(("s1", "#other", "none"),),
        )
        changed = with_channel_renamed(settings, "s1", "#Test", "#Tea")
        self.assertEqual(changed.servers[0].channels, "#Tea secret, #other")
        self.assertEqual(changed.place_speech, (("s1", "#tea", "mentions"), ("s2", "#test", "off")))
        self.assertEqual(changed.place_sounds, (("s1", "#tea", "off"),))
        self.assertEqual(changed.channel_noise, settings.channel_noise)
        self.assertEqual(with_channel_renamed(settings, "s1", "#nowhere", "#x"), settings)


class RenameWindowTests(WindowTestCase):
    settings_changes = {"buffers": True, "channel_renames": True, "place_speech": (("loc1", "#test", "off"),)}

    def test_the_window_and_saved_channels_follow(self):
        conn = self.sign_in()
        self.frame.buffers.show(("loc1", "#test"))
        before = list(self.frame.buffers.buffer(("loc1", "#test")).lines)
        conn.handle_line(":srv RENAME #test #tea :moved")
        settle()
        buffers = self.frame.buffers
        self.assertNotIn(("loc1", "#test"), buffers.others)
        renamed = buffers.others[("loc1", "#tea")]
        self.assertEqual(renamed.place, "#tea")
        self.assertEqual(renamed.lines[: len(before)], before)
        self.assertEqual(buffers.shown, ("loc1", "#tea"))
        self.assertTrue(self.lines()[-2].endswith("#test is now called #tea, because: moved."))
        self.assertTrue(self.lines()[-1].endswith("Your saved choices for #test now go with #tea."))
        self.assertEqual(self.frame.settings.servers[0].channels, "#tea")
        self.assertEqual(self.frame.settings.place_speech, (("loc1", "#tea", "off"),))
        self.assertEqual(conn.profile.channels, "#tea")
        self.assertIn("Your saved choices for #test now go with #tea.", self.speaker.spoken)


# ---- 3.14: saved messages -------------------------------------------------------------


class SavedFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp(prefix="saved-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": folder}))

    def test_kept_and_read_back(self):
        items = [SavedMessage("bob: hi", "Libera, #test", "2026-12-09 10:00"), SavedMessage("two")]
        self.assertTrue(saved_messages.store(items))
        self.assertEqual(saved_messages.load(), items)

    def test_only_the_newest_are_kept(self):
        saved_messages.store([SavedMessage(str(n)) for n in range(MAX_SAVED + 5)])
        loaded = saved_messages.load()
        self.assertEqual(len(loaded), MAX_SAVED)
        self.assertEqual(loaded[-1].text, str(MAX_SAVED + 4))

    def test_a_damaged_file_is_nothing(self):
        path = saved_messages.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        for text in ("not json", '{"a": 1}', json.dumps([{"text": 5}, "x", {"text": "ok", "where": 3}])):
            path.write_text(text, encoding="utf-8")
            self.assertEqual(saved_messages.load(), [SavedMessage("ok")] if "ok" in text else [])

    def test_in_a_backup(self):
        self.assertIn(saved_messages.FILE_NAME, FILES)


class SavedWordsTests(unittest.TestCase):
    def test_list_line_and_short(self):
        self.assertEqual(list_line(SavedMessage("hi", "#a", "today")), "hi, in #a, saved today")
        self.assertEqual(list_line(SavedMessage("hi")), "hi")
        self.assertLessEqual(len(short("x" * 300)), 80)

    def test_keys(self):
        for key, command in (("Ctrl+F11", "/savemessage"), ("Shift+F11", "/saved")):
            self.assertIn((key, command, ""), DEFAULT_KEYS)
            self.assertIsNone(refused(key))


class SavedWindowTests(WindowTestCase):
    def show_modal(self, dialog):
        if isinstance(dialog, SavedDialog):
            self.shown.append("SavedDialog")
            self.dialog_lines = [dialog.saved_list.GetString(i) for i in range(dialog.saved_list.GetCount())]
            getattr(self, "in_dialog", lambda d: None)(dialog)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_nothing_saved_yet(self):
        self.frame.commands.handle("/saved")
        self.assertIn("You have no saved messages", self.speaker.spoken[-1])
        self.assertNotIn("SavedDialog", self.shown)

    def test_save_the_newest_then_list_and_copy(self):
        self.sign_in()
        newest = self.lines()[-1]
        count = len(self.lines())
        self.frame.commands.handle("/savemessage")
        self.assertTrue(self.speaker.spoken[-1].startswith("Saved: "))
        self.assertEqual(len(self.lines()), count, "nothing is added to the message list")
        self.frame.commands.handle("/savemessage")
        self.assertIn("already saved", self.speaker.spoken[-1])
        self.in_dialog = lambda dialog: press(dialog.copy_button)
        self.frame.commands.handle("/saved")
        self.assertEqual(self.dialog_lines[0].split(", saved ")[0], newest)
        self.assertEqual(self.copied, [newest])
        self.assertEqual(self.speaker.spoken[-1], "Copied.")

    def test_the_line_you_are_on_and_removing(self):
        self.sign_in()
        index = next(i for i, line in enumerate(self.lines()) if "example.com" in line)
        self.frame.message_choice.menu_line = index  # as the message list's menu does
        self.frame.commands.handle("/savemessage")
        self.frame.message_choice.menu_line = None
        self.assertEqual([item.text for item in saved_messages.load()], [self.lines()[index]])
        self.in_dialog = lambda dialog: press(dialog.remove_button)
        self.frame.commands.handle("/saved")
        self.assertEqual(saved_messages.load(), [])

    def test_in_the_message_lists_menu_with_nothing_else_on(self):
        self.sign_in()
        labels = []

        def popup(menu):
            labels.extend(item.GetItemLabel() for item in menu.GetMenuItems())
            return True

        with mock.patch.object(self.frame.messages, "PopupMenu", popup):
            self.frame.message_choice.on_menu(mock.Mock())
        self.assertEqual(labels, ["&Save this message\tCtrl+F11"])


if __name__ == "__main__":
    unittest.main()
