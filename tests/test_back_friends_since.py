"""Releases 4.61 to 4.63: marked back when you talk after /away (back_on_talk, off at
first), stepping through friends' messages (Control+Shift+F1 and F2), and going to
the first message since you last spoke (Control+Shift+F3, /sincemine)."""

from dataclasses import replace
from datetime import datetime, timedelta

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class BackFriendsSinceTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def said(self):
        return self.speaker.spoken[-1]

    def send(self, text):
        self.frame.commands.send_text(text)
        settle()

    def test_back_on_talk_off_at_first(self):
        self.frame.commands.handle("/away lunch")
        self.conn.sent.clear()
        self.send("hi")
        self.assertNotIn("AWAY", self.conn.sent)
        self.assertTrue(self.conn.away_by_hand)

    def test_back_on_talk(self):
        self.frame.settings = replace(self.frame.settings, back_on_talk=True)
        self.frame.commands.handle("/away lunch")
        self.conn.sent.clear()
        self.send("hi")
        self.assertIn("AWAY", self.conn.sent)
        self.assertFalse(self.conn.away_by_hand)

    def test_friends(self):
        profile = self.conn.profile.id
        self.frame.settings = replace(self.frame.settings, notify_list=((profile, "carol"),))
        review = self.frame.review
        for who in ("carol", "bob", "carol", "bob"):
            review.record(
                f"{who}: hello {len(review.history)}", True, False, who=who, where=(self.conn, "#test")
            )
        last = len(review.history) - 1
        self.frame.commands.handle("/friendback")
        self.assertEqual(self.said(), f"carol: hello {last - 1}")
        self.frame.commands.handle("/friendback")
        self.assertEqual(self.said(), f"carol: hello {last - 3}")
        self.frame.commands.handle("/friendback")
        self.assertEqual(self.said(), "No earlier message from a friend.")

    def test_since_mine(self):
        review = self.frame.review
        self.frame.commands.handle("/sincemine")
        self.assertEqual(self.said(), "You have not said anything here since the program started.")
        self.send("what do you think?")
        self.frame.commands.handle("/sincemine")
        self.assertEqual(self.said(), "Nothing new here since you last spoke.")
        later = datetime.now() + timedelta(seconds=1)
        review.record("bob: I agree", True, False, later, "bob", (self.conn, "#test"))
        review.record("other, carol: elsewhere", True, False, later, "carol", (self.conn, "#other"))
        review.record("carol: me too", True, False, later, "carol", (self.conn, "#test"))
        self.frame.commands.handle("/sincemine")
        self.assertEqual(self.said(), "2 since you last spoke. bob: I agree")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+F1"], "/friendback")
        self.assertEqual(keys["Ctrl+Shift+F2"], "/friendnext")
        self.assertEqual(keys["Ctrl+Shift+F3"], "/sincemine")
