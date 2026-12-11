"""Releases 4.72 to 4.74: 10 messages at a time (Shift+F5 and F6), each person's first
message (Shift+F7 and F8), and asking before sending the same message twice
(ask_repeat, off at first)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class TenFirstTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        review = self.frame.review
        for number in range(25):
            who = ("carol", "dave", "erin")[number % 3] if number > 2 else "carol"
            review.record(f"{who}: message {number}", True, False, who=who)

    def said(self):
        return self.speaker.spoken[-1]

    def test_ten(self):
        self.frame.commands.handle("/tenback")
        self.assertTrue(self.said().endswith("message 15"))
        self.frame.commands.handle("/tenback")
        self.assertTrue(self.said().endswith("message 5"))
        self.frame.commands.handle("/tenback")
        self.assertEqual(self.said(), "Oldest. carol: message 0")
        self.frame.commands.handle("/tennext")
        self.assertTrue(self.said().endswith("message 10"))
        self.frame.commands.handle("/tennext")
        self.frame.commands.handle("/tennext")
        self.assertEqual(self.said(), "End of messages.")

    def test_first(self):
        self.frame.commands.handle("/firstback")
        self.assertEqual(self.said(), "erin: message 5")
        self.frame.commands.handle("/firstback")
        self.assertEqual(self.said(), "dave: message 4")
        self.frame.commands.handle("/firstback")
        self.assertEqual(self.said(), "carol: message 0")
        self.frame.commands.handle("/firstback")
        self.assertEqual(self.said(), "No earlier first message from someone.")

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Shift+F5"], "/tenback")
        self.assertEqual(keys["Shift+F6"], "/tennext")
        self.assertEqual(keys["Shift+F7"], "/firstback")
        self.assertEqual(keys["Shift+F8"], "/firstnext")


class RepeatTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def sent(self):
        return [line for line in self.conn.sent if line.startswith("PRIVMSG")]

    def test_off_at_first(self):
        self.enter("hello")
        self.enter("hello")
        self.assertEqual(self.sent(), ["PRIVMSG #test :hello", "PRIVMSG #test :hello"])

    def test_ask_repeat(self):
        self.frame.settings = replace(self.frame.settings, ask_repeat=True)
        self.enter("hello")
        self.enter("hello")
        self.assertEqual(self.sent(), ["PRIVMSG #test :hello"])
        self.assertIn("You just sent that. Press Enter again to send it again.", self.lines()[-1])
        self.assertEqual(self.frame.input_box.GetValue(), "hello")
        self.enter("hello")
        self.assertEqual(self.sent(), ["PRIVMSG #test :hello", "PRIVMSG #test :hello"])
        self.enter("something else")
        self.assertEqual(self.sent()[-1], "PRIVMSG #test :something else")
