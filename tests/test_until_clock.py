"""Release 4.5: how long until a time (/until), in until_clock.py."""

import unittest
from datetime import datetime
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.until_clock import clock_words, until_text
from test_window import WindowTestCase

NOW = datetime(2026, 12, 10, 14, 45, 20)


class UntilTextTests(unittest.TestCase):
    def test_times(self):
        self.assertEqual(until_text(17, 0, NOW), "2 hours and 15 minutes until 5:00 PM.")
        self.assertEqual(until_text(14, 46, NOW), "1 minute until 2:46 PM.")
        self.assertEqual(until_text(9, 0, NOW), "18 hours and 15 minutes until 9:00 AM tomorrow.")
        self.assertEqual(until_text(0, 0, NOW), "9 hours and 15 minutes until midnight.")
        self.assertEqual(until_text(14, 45, NOW), "It is 2:45 PM now.")

    def test_clock_words(self):
        self.assertEqual(clock_words(0, 5), "12:05 AM")
        self.assertEqual(clock_words(12, 0), "12:00 PM")
        self.assertEqual(clock_words(23, 59), "11:59 PM")


class UntilCommandTests(WindowTestCase):
    def test_command(self):
        with mock.patch("simple_irc.ui.until_clock.datetime") as fake:
            fake.now.return_value = NOW
            self.frame.commands.handle("/until 5pm")
            self.assertEqual(self.speaker.spoken[-1], "2 hours and 15 minutes until 5:00 PM.")
            self.frame.commands.handle("/until 5:30 pm")
            self.assertEqual(self.speaker.spoken[-1], "2 hours and 45 minutes until 5:30 PM.")
            self.frame.commands.handle("/until")
            self.assertEqual(self.speaker.spoken[-1], "9 hours and 15 minutes until midnight.")
        self.frame.commands.handle("/until soon")
        self.assertIn("Usage: /until", self.speaker.spoken[-1])
        self.frame.commands.handle("/until 25:00")
        self.assertIn("Usage: /until", self.speaker.spoken[-1])
