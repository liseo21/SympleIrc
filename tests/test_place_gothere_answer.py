"""Releases 4.40 and 4.41: going to the message's channel (Alt+Shift+Enter,
/gothere), and answering there (the answer_there setting)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from test_window import WindowTestCase, settle


class GoThereAnswerTests(WindowTestCase):
    def talk(self, conn):
        conn.handle_line(":Apple!u@h JOIN #other")
        for line in (
            ":carol!u@h PRIVMSG #test :carol one",
            ":bob!u@h PRIVMSG #other :bob in other",
        ):
            conn.handle_line(line)
        conn.switch_to("#test")
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_the_channel_is_already_said(self):
        """Why there is no setting to say it: in two channels, every message names its own."""
        conn = self.sign_in()
        self.talk(conn)
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "Local, other, bob: bob in other")

    def test_go_there(self):
        conn = self.sign_in()
        self.talk(conn)
        self.assertEqual(conn.channel, "#test")
        self.frame.review.step("chat", -1)  # bob, in #other
        self.frame.commands.handle("/gothere")
        self.assertEqual(conn.channel, "#other")
        self.assertEqual(self.said(), "Now in Local, #other.")

    def test_go_there_when_closed(self):
        conn = self.sign_in()
        self.talk(conn)
        conn.handle_line(":Apple!u@h PART #other")
        settle()
        self.frame.review.step("chat", -1)
        self.frame.commands.handle("/gothere")
        self.assertEqual(self.said(), "#other is not open any more.")

    def test_answer_there(self):
        conn = self.sign_in()
        self.talk(conn)
        self.assertFalse(self.frame.settings.answer_there)
        self.frame.review.step("chat", -1)  # bob, in #other
        self.frame.commands.handle("/answerthis")
        self.assertEqual(conn.channel, "#test", "off at first: you stay where you are")
        self.frame.settings = replace(self.frame.settings, answer_there=True)
        self.frame.commands.handle("/answerthis")
        self.assertEqual(conn.channel, "#other")
        self.assertEqual(self.frame.input_box.GetValue(), "bob: ")
        self.assertEqual(self.said(), "Answering bob.")

    def test_key_is_bound(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Alt+Shift+Enter"], "/gothere")
