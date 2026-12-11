"""Releases 4.78 to 4.80: messages after a quiet spell (Alt+F11 and F12), messages to
whoever sent the one you are on (Control+F1 and F3), and the reading keys saying a
long quiet (say_gap, off at first)."""

from dataclasses import replace
from datetime import datetime, timedelta

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.review_buffer import quiet_for
from test_window import WindowTestCase

START = datetime(2026, 12, 11, 14, 0)


class GapToQuietTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        review = self.frame.review
        lines = [
            (0, "bob", "bob: morning"),
            (1, "carol", "carol: bob: hi there"),
            (40, "dave", "dave: anyone around?"),
            (41, "bob", "bob: yes"),
            (42, "carol", "carol: Bob, welcome back"),
            (43, "erin", "erin: bobby is here"),
        ]
        for minute, who, text in lines:
            review.record(text, True, False, START + timedelta(minutes=minute), who=who)

    def said(self):
        return self.speaker.spoken[-1]

    def test_gap(self):
        self.frame.commands.handle("/gapback")
        self.assertEqual(self.said(), "dave: anyone around?")
        self.frame.commands.handle("/gapback")
        self.assertEqual(self.said(), "No earlier message after a quiet spell.")

    def test_to(self):
        self.frame.commands.handle("/gapback")  # on dave's message: nothing to dave
        self.frame.commands.handle("/toback")
        self.assertEqual(self.said(), "No messages to dave yet.")
        self.frame.review.chat_pos = 3  # bob: yes
        self.frame.commands.handle("/toback")
        self.assertEqual(self.said(), "carol: bob: hi there")
        self.frame.commands.handle("/tonext")
        self.assertEqual(self.said(), "carol: Bob, welcome back")
        self.frame.commands.handle("/tonext")
        self.assertEqual(self.said(), "No later message to bob.")

    def test_say_gap(self):
        self.frame.settings = replace(self.frame.settings, say_gap=True)
        self.frame.review.chat_pos = 3
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "dave: anyone around?. After 39 minutes of quiet.")
        self.frame.review.step("chat", 1)
        self.assertEqual(self.said(), "bob: yes")

    def test_say_gap_off(self):
        self.frame.review.chat_pos = 3
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "dave: anyone around?")

    def test_quiet_for(self):
        self.assertEqual(quiet_for(60), "1 minute")
        self.assertEqual(quiet_for(25 * 60), "25 minutes")
        self.assertEqual(quiet_for(3 * 3600), "3 hours")
        self.assertEqual(quiet_for(2 * 86400), "2 days")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+F11"], "/gapback")
        self.assertEqual(keys["Alt+F12"], "/gapnext")
        self.assertEqual(keys["Ctrl+F1"], "/toback")
        self.assertEqual(keys["Ctrl+F3"], "/tonext")
