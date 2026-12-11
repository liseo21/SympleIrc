"""Releases 4.64 to 4.66: no new messages spoken while you read back (quiet_reading),
stepping through operators' messages (Control+Shift+F4 and F5), and Control+J going
to the first unread message (jump_first_unread). The two choices are off at first."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class QuietOpsUnreadTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def said(self):
        return self.speaker.spoken[-1]

    def post(self, line):
        self.conn.handle_line(line)
        settle()

    def test_quiet_reading(self):
        self.frame.settings = replace(self.frame.settings, quiet_reading=True, say_arrived=False)
        review = self.frame.review
        review.step("chat", -1)  # reading back
        spoken = len(self.speaker.spoken)
        self.post(":carol!c@h PRIVMSG #test :while you read")
        self.assertEqual(len(self.speaker.spoken), spoken)
        self.post(":carol!c@h PRIVMSG #test :Apple: look")  # a mention is still spoken
        self.assertIn("Apple: look", self.said())
        review.step("chat", 1)
        review.step("chat", 1)
        review.step("chat", 1)
        self.assertIn("End of messages. 2 came while you were reading.", self.said())
        self.post(":carol!c@h PRIVMSG #test :at the end now")
        self.assertIn("at the end now", self.said())

    def test_quiet_reading_off_at_first(self):
        self.assertFalse(self.frame.settings.quiet_reading)
        self.frame.review.step("chat", -1)
        self.post(":carol!c@h PRIVMSG #test :while you read")
        self.assertIn("while you read", self.said())

    def test_operators(self):
        self.post(":carol!c@h PRIVMSG #test :not an op")
        self.post(":bob!b@h PRIVMSG #test :rules are pinned")
        self.post(":carol!c@h PRIVMSG #test :ok")
        self.frame.commands.handle("/opback")
        self.assertIn("bob: rules are pinned", self.said())
        self.frame.commands.handle("/opback")
        self.assertIn("bob: see https://example.com apple", self.said())
        self.frame.commands.handle("/opback")
        self.assertEqual(self.said(), "No earlier message from an operator.")

    def unread_in_other(self):
        self.post(":Apple!u@h JOIN #other")
        self.conn.switch_to("#test")
        settle()
        for text in ("first new", "second new", "third new"):
            self.post(f":carol!c@h PRIVMSG #other :{text}")

    def test_jump_first_unread(self):
        self.frame.settings = replace(self.frame.settings, jump_first_unread=True)
        self.unread_in_other()
        self.frame.commands.handle("/jump")
        settle()
        self.assertEqual(self.conn.channel, "#other")
        # sign_in already posted "hello there" in #other, so 4 are new.
        self.assertIn("It had 4 new. The first: Local, bob: hello there", self.lines()[-1])
        self.frame.review.step("chat", 1)
        self.assertIn("first new", self.said())

    def test_jump_off_at_first_reads_them_all(self):
        self.unread_in_other()
        self.frame.commands.handle("/jump")
        settle()
        self.assertIn("first new", self.lines()[-1])
        self.assertIn("third new", self.lines()[-1])

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+F4"], "/opback")
        self.assertEqual(keys["Ctrl+Shift+F5"], "/opnext")
