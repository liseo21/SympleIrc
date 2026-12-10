"""Releases 4.55 to 4.57: talking privately with whoever sent the message you are on
(Alt+Shift+F9, /privatethis), the reading keys skipping very short messages
(skip_short, off at first), and passing on the message you are on (/forwardthis)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class PrivateShortForwardTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()
        review = self.frame.review
        for who, text in (("carol", "carol: are you there?"), ("bob", "bob: ok"), ("bob", "bob: lol")):
            review.record(text, chat=True, mention=False, who=who, where=(self.conn, "#test"))

    def said(self):
        return self.speaker.spoken[-1]

    def test_private_this(self):
        review = self.frame.review
        review.step("chat", -1)  # on bob's "lol"
        self.frame.commands.handle("/privatethis")
        settle()
        self.assertEqual(self.conn.channel, "bob")
        self.assertIn("Now talking privately with bob", self.lines()[-1])

    def test_skip_short_off_at_first(self):
        self.assertFalse(self.frame.settings.skip_short)
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "bob: lol")

    def test_skip_short(self):
        self.frame.settings = replace(self.frame.settings, skip_short=True)
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "carol: are you there?")

    def test_forward_this(self):
        review = self.frame.review
        review.step("chat", -1)
        review.step("chat", -1)
        review.step("chat", -1)  # on carol's question
        self.frame.commands.handle("/forwardthis dave")
        settle()
        self.assertIn("PRIVMSG dave :carol said in #test: are you there?", self.conn.sent)

    def test_forward_needs_a_name(self):
        self.frame.commands.handle("/forwardthis")
        self.assertEqual(self.said(), "Usage: /forwardthis and a name, such as /forwardthis bob.")
        self.assertEqual(self.conn.sent, [])

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+F9"], "/privatethis")
        self.assertEqual(keys["Alt+Shift+F11"], "/forwardthis ...")
