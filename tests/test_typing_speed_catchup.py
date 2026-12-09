"""Releases 3.60 to 3.62: who is typing (/typing), a faster or slower voice
(/faster and /slower) and catching up (/catchup), in typing_speed_catchup.py."""

import time
from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from test_window import WindowTestCase, settle


class TypingTests(WindowTestCase):
    def test_typing(self):
        conn = self.sign_in()
        self.frame.commands.handle("/typing")
        self.assertEqual(self.speaker.spoken[-1], "No one is typing in #test right now.")
        conn.handle_line("@+typing=active :bob!u@h TAGMSG #test")
        conn.handle_line("@+typing=active :carol!u@h TAGMSG #test")
        settle()
        self.frame.commands.handle("/typing")
        self.assertEqual(self.speaker.spoken[-1], "bob and carol are typing in #test.")
        conn.handle_line("@+typing=done :carol!u@h TAGMSG #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :done now")
        settle()
        self.frame.commands.handle("/typing")
        self.assertEqual(self.speaker.spoken[-1], "No one is typing in #test right now.")
        conn.handle_line("@+typing=active :dave!u@h TAGMSG #test")
        settle()
        later = time.monotonic() + 30
        with mock.patch("simple_irc.ui.typing_speed_catchup.time.monotonic", return_value=later):
            self.frame.commands.handle("/typing")
        self.assertEqual(self.speaker.spoken[-1], "No one is typing in #test right now.", "gone stale")

    def test_private(self):
        conn = self.sign_in()
        conn.handle_line("@+typing=active :bob!u@h TAGMSG Apple")
        conn.switch_to("bob")
        settle()
        self.frame.commands.handle("/typing")
        self.assertEqual(self.speaker.spoken[-1], "bob is typing in bob.")


class SpeedTests(WindowTestCase):
    def test_speed(self):
        self.frame.commands.handle("/faster")
        self.assertIn("Your screen reader keeps its own speed", self.speaker.spoken[-1])
        self.frame.settings = replace(self.frame.settings, speak_with="onecore", voice_rate=50)
        self.frame.commands.handle("/faster")
        self.assertEqual(self.speaker.spoken[-1], "Faster: speed 60 of 100.")
        self.assertEqual(self.saved[-1].voice_rate, 60)
        self.frame.commands.handle("/slower")
        self.frame.commands.handle("/slower")
        self.assertEqual(self.speaker.spoken[-1], "Slower: speed 40 of 100.")
        self.frame.settings = replace(self.frame.settings, voice_rate=100)
        self.frame.commands.handle("/faster")
        self.assertEqual(self.speaker.spoken[-1], "Already the fastest.")

    def test_keys(self):
        for key, command in (("Alt+Shift+F", "/faster"), ("Alt+Shift+S", "/slower")):
            self.assertIn((key, command, ""), DEFAULT_KEYS)
            self.assertIsNone(refused(key))


class CatchupTests(WindowTestCase):
    def test_catchup(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        conn.switch_to("#test")
        self.frame.catchup.check()
        self.frame.commands.handle("/catchup")
        self.assertEqual(
            self.speaker.spoken[-1], "You have not been away from #test since the program started."
        )
        conn.switch_to("#other")
        self.frame.catchup.check()
        for line in (
            ":carol!u@h PRIVMSG #test :hi",
            ":carol!u@h PRIVMSG #test :Apple, are you there?",
            ":dave!u@h PRIVMSG #test :yo",
        ):
            conn.handle_line(line)
        settle()
        conn.switch_to("#test")
        self.frame.commands.handle("/catchup")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("While you were away from #test, "), said)
        self.assertTrue(said.endswith(": 3 messages, from carol 2, dave 1. 1 mentioned you."), said)
        conn.handle_line(":eve!u@h PRIVMSG #test :after you came back")
        settle()
        self.frame.commands.handle("/catchup")
        self.assertEqual(self.speaker.spoken[-1], said, "only while you were away")
        conn.switch_to("#other")
        self.frame.catchup.check()
        conn.switch_to("#test")
        self.frame.commands.handle("/catchup")
        self.assertTrue(self.speaker.spoken[-1].startswith("Nothing was said in #test while you were away"))
