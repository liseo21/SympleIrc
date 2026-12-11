"""Releases 7.1 to 7.4: the emoji list (Control+Shift+7, /emoji), /emoji and a
word, :smile: codes in what you send (emoji_codes, off at first), and emoji said
by name (emoji_names, off at first)."""

import unittest
from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import Settings
from simple_irc.ui import emoji_support
from simple_irc.ui.emoji_support import EmojiDialog
from test_window import WindowTestCase, settle


class EmojiTextTests(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(emoji_support.from_codes("hi :smile: and :+1:"), "hi 😄 and 👍")
        self.assertEqual(emoji_support.from_codes(":grinning_face: :TADA:"), "😀 🎉")
        self.assertEqual(emoji_support.from_codes("at 12:30:45, :nosuchone:"), "at 12:30:45, :nosuchone:")

    def test_names(self):
        self.assertEqual(emoji_support.say_names("great😀"), "great grinning face")
        self.assertEqual(emoji_support.say_names("👍🏽"), "thumbs up sign medium skin tone")
        self.assertEqual(emoji_support.say_names("❤️ ok"), "heavy black heart ok")
        self.assertEqual(emoji_support.say_names("plain words"), "plain words")

    def test_search(self):
        self.assertEqual(emoji_support.search("smile")[0][2], "😄")
        self.assertEqual(emoji_support.search(":tada:")[0][2], "🎉")
        self.assertEqual(emoji_support.search("cat face")[0][0].split()[0], "cat")
        self.assertEqual(emoji_support.search("zzzznothing"), [])
        self.assertGreater(len(emoji_support.emoji_list()), 1000)


class EmojiWindowTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def test_key(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+7"], "/emoji")

    def test_list(self):
        box = self.frame.input_box
        box.SetValue("well ")
        box.SetInsertionPointEnd()

        def choose(dialog):
            dialog.search_box.SetValue("party popper")
            dialog.put()
            return dialog.ended

        with mock.patch.object(EmojiDialog, "ShowModal", choose):
            self.frame.commands.handle("/emoji")
        self.assertEqual(box.GetValue(), "well 🎉")
        self.assertEqual(self.speaker.spoken[-1], "party popper put in the typing box.")

    def test_word(self):
        box = self.frame.input_box
        box.SetValue("")
        self.frame.commands.handle("/emoji smile")
        self.assertEqual(box.GetValue(), "😄")
        self.frame.commands.handle("/emoji zzzznothing")
        self.assertIn("No emoji called zzzznothing", self.speaker.spoken[-1])

    def test_codes_when_sending(self):
        self.assertFalse(Settings().emoji_codes)
        box = self.frame.input_box
        box.SetValue("plain :smile:")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.assertIn("You: plain :smile:", self.lines()[-1], "off at first")
        self.frame.settings = replace(self.frame.settings, emoji_codes=True)
        box.SetValue("now :smile:")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.assertIn("You: now 😄", self.lines()[-1])

    def test_names_when_speaking(self):
        self.assertFalse(Settings().emoji_names)
        self.conn.handle_line(":bob!u@h PRIVMSG #test :nice 🎉")
        settle()
        self.assertIn("nice 🎉", self.speaker.spoken[-1], "off at first")
        self.frame.settings = replace(self.frame.settings, emoji_names=True)
        self.conn.handle_line(":bob!u@h PRIVMSG #test :nice 🎉")
        settle()
        self.assertIn("nice party popper", self.speaker.spoken[-1])
        self.assertIn("nice 🎉", self.lines()[-1], "the list still shows the emoji")
