"""Releases 4.34 to 4.36: the reading keys staying in the channel you are in (the
review_here setting), opening the link in the message you are on (Alt+Shift+U),
and hearing about whoever sent it (Alt+Shift+V)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class HereOpenAboutTests(WindowTestCase):
    def talk(self, conn):
        for line in (
            ":carol!u@h PRIVMSG #test :carol in test",
            ":bob!u@h PRIVMSG #other :bob in other",
            ":carol!u@h PRIVMSG #test :carol again https://one.example.org and https://two.example.org",
            ":bob!u@h PRIVMSG #other :bob again",
        ):
            conn.handle_line(line)
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def stay_here(self):
        self.frame.settings = replace(self.frame.settings, review_here=True)

    def test_off_at_first_steps_through_everything(self):
        conn = self.sign_in()
        self.talk(conn)
        self.assertFalse(self.frame.settings.review_here)
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "Local, bob: bob again")

    def test_stays_in_the_channel(self):
        conn = self.sign_in()
        self.talk(conn)
        self.stay_here()
        self.assertEqual(conn.channel, "#test")
        review = self.frame.review
        review.step("chat", -1)
        self.assertIn("carol again", self.said())
        review.step("chat", -1)
        self.assertEqual(self.said(), "Local, carol: carol in test")
        review.step("chat", -1)  # past bob's #other line, to the link sign_in posted
        self.assertIn("example.com", self.said())
        review.step("chat", -1)
        self.assertTrue(self.said().startswith("Oldest. "))
        self.assertIn("example.com", self.said())
        self.frame.commands.handle("/newest")
        self.assertIn("carol again", self.said())
        self.frame.commands.handle("/follow")
        self.assertEqual(self.said(), "Local, carol: carol in test")
        self.assertTrue(review.position_text().startswith("Message 2 of 3, from carol"))

    def test_open_this(self):
        conn = self.sign_in()
        self.talk(conn)
        self.stay_here()
        self.frame.commands.handle("/openthis")  # the newest here: carol's, with two links
        self.assertEqual(self.opened[-1], "https://one.example.org")
        self.assertIn("/openthis 2 opens the second", "\n".join(self.lines()))
        self.frame.commands.handle("/openthis 2")
        self.assertEqual(self.opened[-1], "https://two.example.org")
        self.frame.commands.handle("/openthis 3")
        self.assertEqual(self.said(), "That message has only 2 links.")
        self.frame.commands.handle("/openthis two")
        self.assertIn("Usage: /openthis", self.said())

    def test_open_this_without_a_link(self):
        conn = self.sign_in()
        self.talk(conn)
        opened = len(self.opened)
        self.frame.commands.handle("/openthis")  # bob again
        self.assertEqual(self.said(), "That message has no link.")
        self.assertEqual(len(self.opened), opened)

    def test_about_this(self):
        conn = self.sign_in()
        self.talk(conn)
        self.stay_here()
        review = self.frame.review
        review.step("chat", -1)  # carol again, in #test
        self.assertTrue(
            review.about_text().startswith("carol is still in #test. 2 of the messages kept are from carol")
        )
        conn.handle_line(":carol!u@h PART #test")
        settle()
        self.frame.commands.handle("/aboutthis")
        self.assertTrue(self.said().startswith("carol is no longer in #test."))

    def test_about_nothing(self):
        self.frame.commands.handle("/aboutthis")
        self.assertEqual(self.said(), "Nothing here yet.")

    def test_keys_are_bound(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+U"], "/openthis")
        self.assertEqual(keys["Alt+Shift+V"], "/aboutthis")
