"""Releases 5.3 and 5.4: /lastgo goes to where someone last spoke, with your
reading place on that message; /aboutthis says when they are marked away."""

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class LastGoAwayTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.conn.channel = "#test"

    def said(self):
        return self.speaker.spoken[-1]

    def test_last_go(self):
        self.conn.handle_line(":carol!u@h PRIVMSG #other :over here")
        self.conn.handle_line(":dave!u@h PRIVMSG #test :later")
        settle()
        self.frame.commands.handle("/lastgo carol")
        self.assertIn("Now in", self.said())
        self.assertIn("carol: over here", self.said())
        self.assertEqual(self.conn.channel, "#other")
        review = self.frame.review
        self.assertIn("over here", review.history[review.chat_pos or 0])
        self.frame.commands.handle("/lastgo nobody")
        self.assertEqual(self.said(), "Nothing from nobody has been kept.")
        self.frame.commands.handle("/lastgo")
        self.assertIn("Usage: /lastgo", self.said())

    def test_about_this_says_away(self):
        self.conn.handle_line(":carol!u@h PRIVMSG #test :hi")
        self.conn.handle_line(":carol!u@h AWAY :lunch")
        settle()
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/aboutthis")
        self.assertIn("carol is marked away.", self.said())
        self.conn.handle_line(":carol!u@h AWAY")
        settle()
        self.frame.commands.handle("/aboutthis")
        self.assertNotIn("away", self.said())
