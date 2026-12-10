"""Releases 4.37 to 4.39: read on to the newest (Alt+Shift+G), go back in time
(/ago 10m), and return after a jump (Alt+Shift+Z)."""

from datetime import datetime, timedelta

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase


class ReadOnAgoReturnTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.now = datetime(2026, 12, 10, 12, 0)
        review = self.frame.review
        for minutes, who, text in (
            (30, "bob", "half an hour ago"),
            (8, "carol", "eight minutes ago"),
            (5, "bob", "five minutes ago"),
            (1, "carol", "a minute ago"),
        ):
            review.record(text, chat=True, mention=False, when=self.now - timedelta(minutes=minutes), who=who)

    def said(self):
        return self.speaker.spoken[-1]

    def test_read_on(self):
        review = self.frame.review
        self.frame.commands.handle("/readon")
        self.assertIn("after the newest message", self.said())
        review.step("chat", -1)
        review.step("chat", -1)
        review.step("chat", -1)  # on "eight minutes ago"
        self.frame.commands.handle("/readon")
        self.assertEqual(self.said(), "five minutes ago\na minute ago")
        self.assertEqual(review.chat_pos, 3)
        self.frame.commands.handle("/readon")
        self.assertEqual(self.said(), "That is the newest message.")

    def test_ago(self):
        review = self.frame.review
        review.ago(10 * 60, self.now)
        self.assertEqual(self.said(), "eight minutes ago")
        review.step("chat", 1)
        self.assertEqual(self.said(), "five minutes ago")
        review.ago(3600, self.now)
        self.assertEqual(self.said(), "Oldest. half an hour ago")
        review.ago(30, self.now)
        self.assertIn("Nothing has been said since then", self.said())

    def test_ago_needs_a_time(self):
        self.frame.commands.handle("/ago soon")
        self.assertIn("Usage: /ago", self.said())

    def test_return_after_a_jump(self):
        review = self.frame.review
        self.frame.commands.handle("/return")
        self.assertEqual(self.said(), "No jump to go back from.")
        review.step("chat", -1)
        review.step("chat", -1)  # on "five minutes ago"
        self.frame.commands.handle("/oldest")
        self.frame.commands.handle("/return")
        self.assertEqual(self.said(), "five minutes ago")
        self.frame.commands.handle("/return")  # and back to where the jump went
        self.assertEqual(self.said(), "half an hour ago")

    def test_return_to_the_end(self):
        self.frame.commands.handle("/oldest")
        self.frame.commands.handle("/return")
        self.assertEqual(self.said(), "Back after the newest message.")

    def test_keys_are_bound(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+G"], "/readon")
        self.assertEqual(keys["Alt+Shift+Z"], "/return")
