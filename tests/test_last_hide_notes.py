"""Releases 3.43 to 3.45: what someone last said (last_said.py), hiding messages
with some words (/hidewords), and a note of your own for a channel (channel_notes.py)."""

import unittest
from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings import say_as
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_place_notes,
    place_note,
    settings_from_data,
    with_channel_renamed,
    with_place_note,
)
from test_window import WindowTestCase, settle


class LastSaidTests(WindowTestCase):
    def test_last(self):
        self.frame.commands.handle("/last bob")
        self.assertIn("bob has not said anything", self.speaker.spoken[-1])
        conn = self.sign_in()
        conn.handle_line(":Bob!u@h PRIVMSG #test :see you there")
        settle()
        self.frame.commands.handle("/last @bob")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("Bob, "), said)
        self.assertTrue(said.endswith("ago in #test: see you there"), said)
        conn.handle_line(":Bob!u@h PRIVMSG Apple :psst")
        settle()
        self.frame.commands.handle("/last bob")
        self.assertTrue(self.speaker.spoken[-1].endswith("ago privately: psst"))
        self.frame.commands.handle("/last")
        self.assertIn("Usage: /last", self.speaker.spoken[-1])


class HideWordsTests(unittest.TestCase):
    def test_has_any(self):
        self.assertTrue(say_as.has_any(("spoiler",), "big SPOILER ahead"))
        self.assertFalse(say_as.has_any(("spoiler",), "spoilers"), "whole words")
        self.assertFalse(say_as.has_any((), "spoiler"))

    def test_hidden(self):
        conn = make_connection(FakeFrame(hidden_words=("spoiler",)))
        registered(conn)
        conn.handle_line(":bob!u@h PRIVMSG #test :spoiler: he wins")
        self.assertTrue(conn.frame.messages[-1].hidden)
        conn.handle_line(f":bob!u@h PRIVMSG #test :{conn.nick}, spoiler for you")
        self.assertFalse(conn.frame.messages[-1].hidden, "a mention still shows")
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :spoiler")
        self.assertFalse(conn.frame.messages[-1].hidden, "and a private message")
        self.assertEqual(settings_from_data({"hidden_words": "a, b"}).hidden_words, ("a", "b"))
        self.assertEqual(DEFAULT_SETTINGS.hidden_words, ())


class HideWordsWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/hidewords")
        self.assertIn("No words hide messages", self.speaker.spoken[-1])
        self.frame.commands.handle("/hidewords spoiler, crypto")
        self.assertEqual(
            self.speaker.spoken[-1], "Channel messages with these words are hidden: spoiler, crypto."
        )
        self.assertEqual(self.saved[-1].hidden_words, ("spoiler", "crypto"))
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :buy crypto now")
        settle()
        self.assertFalse(any("crypto" in line for line in self.lines()))
        self.frame.commands.handle("/hidewords off")
        self.assertEqual(self.frame.settings.hidden_words, ())


class NoteTableTests(unittest.TestCase):
    def test_table(self):
        table = with_place_note((), "s1", "#Work", "ask about Friday")
        self.assertEqual(place_note(table, "s1", "#WORK"), "ask about Friday")
        self.assertEqual(with_place_note(table, "s1", "#work", ""), ())
        self.assertEqual(
            clean_place_notes([["s1", "#a", "  hi  there "], ["s1", "#b", ""], 5]),
            (("s1", "#a", "hi there"),),
        )
        settings = replace(DEFAULT_SETTINGS, place_notes=table)
        self.assertEqual(
            with_channel_renamed(settings, "s1", "#work", "#jobs").place_notes,
            (("s1", "#jobs", "ask about Friday"),),
        )

    def test_said_on_joining(self):
        conn = make_connection(FakeFrame(), id="s1")
        conn.frame.settings = replace(conn.frame.settings, place_notes=(("s1", "#test", "be kind"),))
        registered(conn, ("#test",))
        conn.handle_line(f":{conn.nick}!u@h JOIN #again")
        self.assertFalse(any("Your note" in m.text for m in conn.frame.messages))
        conn.handle_line(f":{conn.nick}!u@h PART #test")
        conn.handle_line(f":{conn.nick}!u@h JOIN #test")
        self.assertEqual(conn.frame.messages[-1].text, "Your note for #test: be kind")


class NoteWindowTests(WindowTestCase):
    def test_typed_and_heard_on_moving(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.frame.commands.handle("/channelnote")
        self.assertIn("#test has no note", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelnote ask about the meetup")
        self.assertIn("You will hear it when you join or go to #test", self.speaker.spoken[-1])
        self.assertEqual(self.saved[-1].place_notes, (("loc1", "#test", "ask about the meetup"),))
        self.frame.topic_on_move.check()
        conn.switch_to("#other")
        self.frame.topic_on_move.check()
        conn.switch_to("#test")
        self.frame.topic_on_move.check()
        self.assertEqual(self.speaker.spoken[-1], "Your note: ask about the meetup")
        self.frame.commands.handle("/channelnote off")
        self.assertEqual(self.frame.settings.place_notes, ())


if __name__ == "__main__":
    unittest.main()
