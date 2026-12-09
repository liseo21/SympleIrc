"""Releases 3.66 to 3.68: spelling a name (/letters), ignoring someone for a
while (/ignore bob 1h) and who came and went (/joined)."""

import time
import unittest
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.letters_comings import spelled
from test_window import WindowTestCase, settle


class LettersTests(unittest.TestCase):
    def test_spelled(self):
        self.assertEqual(spelled("Bob_9"), "capital B, o, b, underscore, 9")
        self.assertEqual(spelled("[x]|"), "open bracket, x, close bracket, bar")


class LettersWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/letters bob-1")
        self.assertEqual(self.speaker.spoken[-1], "b, o, b, dash, 1")
        self.frame.commands.handle("/letters")
        self.assertIn("Usage: /letters", self.speaker.spoken[-1])
        self.frame.commands.handle("/letters " + "x" * 61)
        self.assertIn("too long", self.speaker.spoken[-1])


class TimedIgnoreTests(WindowTestCase):
    def test_for_a_while(self):
        conn = self.sign_in()
        self.frame.commands.handle("/ignore carol 1h")
        settle()
        self.assertIn("Ignoring carol for 1 hour, until", self.speaker.spoken[-1])
        self.assertEqual(self.frame.settings.ignored, (), "not kept in your settings")
        count = len(self.lines())
        conn.handle_line(":carol!u@h PRIVMSG #test :you cannot see me")
        settle()
        self.assertEqual(len(self.lines()), count)
        self.frame.commands.handle("/ignore")
        settle()
        self.assertIn("You are ignoring: carol for ", self.speaker.spoken[-1])
        later = time.time() + 3601
        with mock.patch("simple_irc.network.server_connection.time.time", return_value=later):
            conn.handle_line(":carol!u@h PRIVMSG #test :back again")
        settle()
        self.assertTrue(any("back again" in line for line in self.lines()), "the hour is up")
        self.frame.commands.handle("/ignore carol 10m")
        settle()
        self.frame.commands.handle("/unignore carol")
        settle()
        self.assertEqual(self.speaker.spoken[-1], "No longer ignoring carol.")
        self.frame.commands.handle("/ignore carol soon")
        settle()
        self.assertIn("Usage: /ignore name", self.speaker.spoken[-1])

    def test_for_good_replaces_a_while(self):
        conn = self.sign_in()
        self.frame.commands.handle("/ignore carol 10m")
        settle()
        self.frame.commands.handle("/ignore carol")
        settle()
        self.assertEqual(self.frame.settings.ignored, ("carol",))
        self.assertNotIn("carol", conn.ignored_until)


class JoinedTests(WindowTestCase):
    def test_joined(self):
        self.frame.commands.handle("/joined")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/joined")
        self.assertEqual(self.speaker.spoken[-1], "No one joined or left #test in the last 10 minutes.")
        for line in (
            ":dave!u@h JOIN #test",
            ":carol!u@h PART #test",
            ":bob!u@h QUIT :bye",
            ":Apple!u@h JOIN #other",
        ):
            conn.handle_line(line)
        settle()
        self.frame.commands.handle("/joined")
        self.assertEqual(
            self.speaker.spoken[-1], "In the last 10 minutes in #test: dave joined, carol left, bob quit."
        )
        later = time.time() + 3600
        with mock.patch("simple_irc.ui.letters_comings.time.time", return_value=later):
            self.frame.commands.handle("/joined")
        self.assertIn("No one joined or left", self.speaker.spoken[-1])
        self.frame.commands.handle("/joined soon")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])
