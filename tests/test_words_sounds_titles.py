"""Releases 3.40 to 3.42: saying less of a long message (/speakwords), a sound for
one person (person_sounds.py), and saying what a link is (link_titles.py)."""

import unittest
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.network import link_titles
from simple_irc.settings.say_as import shortened
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_person_sounds,
    clean_speak_words,
    person_sound,
)
from test_window import WindowTestCase, settle

# ---- 3.40: saying less of a long message ----------------------------------------------------------


class ShortenedTests(unittest.TestCase):
    def test_shortened(self):
        self.assertEqual(shortened("one two three four", 2), "one two, and more")
        self.assertEqual(shortened("one two", 2), "one two")
        self.assertEqual(shortened("one two three", 0), "one two three")

    def test_cleaned(self):
        self.assertEqual(clean_speak_words(40), 40)
        for bad in (2, 1000, "40", True, None):
            self.assertEqual(clean_speak_words(bad), 0, bad)
        self.assertEqual(DEFAULT_SETTINGS.speak_words, 0)


class SpeakWordsWindowTests(WindowTestCase):
    def test_typed_and_heard(self):
        self.frame.commands.handle("/speakwords")
        self.assertIn("All of each new message is said", self.speaker.spoken[-1])
        self.frame.commands.handle("/speakwords 5")
        self.assertIn("At most 5 words", self.speaker.spoken[-1])
        self.assertEqual(self.saved[-1].speak_words, 5)
        conn = self.sign_in()
        long = "a b c d e f g h i j"
        conn.handle_line(f":bob!u@h PRIVMSG #test :{long}")
        settle()
        self.assertTrue(self.speaker.spoken[-1].endswith(", and more"), self.speaker.spoken[-1])
        self.assertTrue(self.lines()[-1].endswith(long), "the message list has it all")
        self.frame.commands.handle("/speakwords 2")
        self.assertIn("from 5 to 500", self.speaker.spoken[-1])
        self.frame.commands.handle("/speakwords off")
        self.assertEqual(self.frame.settings.speak_words, 0)


# ---- 3.41: a sound for one person -------------------------------------------------------------


class PersonSoundTests(unittest.TestCase):
    def test_table(self):
        table = clean_person_sounds([["Bob", "join"], ["bob", "leave"], ["x", "boom"], ["a b", "join"], 5])
        self.assertEqual(table, (("bob", "leave"),))
        self.assertEqual(person_sound(table, "BOB"), "leave")
        self.assertEqual(person_sound(table, "carol"), "")

    def test_played(self):
        conn = make_connection(FakeFrame(person_sounds=(("bob", "join"),)))
        registered(conn)
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        self.assertEqual(conn.frame.messages[-1].sound, "join")
        conn.handle_line(f":bob!u@h PRIVMSG #test :hi {conn.nick}")
        self.assertEqual(conn.frame.messages[-1].sound, "mention", "a mention keeps its sound")
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :psst")
        self.assertEqual(conn.frame.messages[-1].sound, "private")
        conn.handle_line(":carol!u@h PRIVMSG #test :hi")
        self.assertEqual(conn.frame.messages[-1].sound, "message")


class PersonSoundWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/personsound")
        self.assertIn("No one has a sound of their own", self.speaker.spoken[-1])
        with mock.patch.object(self.frame, "play_sound") as play:
            self.frame.commands.handle("/personsound bob join")
        play.assert_called_once_with("join")
        self.assertEqual(self.speaker.spoken[-1], "bob's messages now play the join sound.")
        self.assertEqual(self.saved[-1].person_sounds, (("bob", "join"),))
        self.frame.commands.handle("/personsound bob boom")
        self.assertIn("Usage: /personsound", self.speaker.spoken[-1])
        self.frame.commands.handle("/personsound BOB off")
        self.assertEqual(self.frame.settings.person_sounds, ())
        self.frame.commands.handle("/personsound bob off")
        self.assertIn("has no sound of their own", self.speaker.spoken[-1])


# ---- 3.42: saying what a link is --------------------------------------------------------------


class LinkTitleTests(unittest.TestCase):
    def test_title_in(self):
        page = "<html><head><TITLE lang=en>\n  Python &amp; you\n</title></head></html>"
        self.assertEqual(link_titles.title_in(page), "Python & you")
        self.assertEqual(link_titles.title_in("<p>no title</p>"), "")
        self.assertTrue(link_titles.title_in(f"<title>{'x' * 300}</title>").endswith("..."))

    def test_only_web_addresses(self):
        with self.assertRaises(ValueError):
            link_titles.fetch_title("ftp://example.com/file")

    def run_now(self, target, name, daemon):
        thread = mock.Mock()
        thread.start = target
        return thread

    def test_said_when_chosen(self):
        conn = make_connection(FakeFrame(link_titles=True))
        registered(conn)
        with (
            mock.patch.object(link_titles, "fetch_title", return_value="Python 3.15 released") as fetch,
            mock.patch.object(link_titles.threading, "Thread", side_effect=self.run_now),
        ):
            conn.handle_line(":bob!u@h PRIVMSG #test :see https://example.com/a and https://example.com/b")
        fetch.assert_called_once_with("https://example.com/a")
        self.assertEqual(conn.frame.messages[-1].text, "Link: Python 3.15 released")
        self.assertTrue(conn.frame.messages[-1].speak)

    def test_nothing_said_on_failure_or_unless_chosen(self):
        conn = make_connection(FakeFrame(link_titles=True))
        registered(conn)
        with (
            mock.patch.object(link_titles, "fetch_title", side_effect=OSError("no")),
            mock.patch.object(link_titles.threading, "Thread", side_effect=self.run_now),
        ):
            conn.handle_line(":bob!u@h PRIVMSG #test :see https://example.com")
        self.assertFalse(any(m.text.startswith("Link:") for m in conn.frame.messages))
        conn = make_connection(FakeFrame())
        registered(conn)
        with mock.patch.object(link_titles, "say_title") as say:
            conn.handle_line(":bob!u@h PRIVMSG #test :see https://example.com")
        say.assert_not_called()
        self.assertFalse(DEFAULT_SETTINGS.link_titles)


if __name__ == "__main__":
    unittest.main()
