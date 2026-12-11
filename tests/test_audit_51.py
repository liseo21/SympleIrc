"""Release 5.1: fixes from the audit of 4.69 to 5.0. The typing click keeps quiet
in a channel set to speak nothing or only mentions, and for hushed people; the
answer keys stay in the message's own channel; /msg and /me count as answering."""

from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class AuditFixTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def said(self):
        return self.speaker.spoken[-1]

    def hear(self, who, text, where="#test"):
        self.conn.handle_line(f":{who}!u@h PRIVMSG {where} :{text}")
        settle()

    def clicks(self, line):
        with mock.patch.object(self.frame, "typing_click") as click:
            self.conn.handle_line(line)
            settle()
        return click.call_count

    def test_typing_click_keeps_quiet(self):
        self.frame.settings = replace(self.frame.settings, typing_click=True)
        self.assertEqual(self.clicks("@+typing=active :bob!u@h TAGMSG #test"), 1)
        self.frame.commands.handle("/hush carol")
        self.assertEqual(self.clicks("@+typing=active :carol!u@h TAGMSG #test"), 0, "hushed")
        self.frame.commands.handle("/speak off")
        self.assertEqual(self.clicks("@+typing=active :dave!u@h TAGMSG #test"), 0, "channel speaks nothing")

    def test_answer_keys_stay_in_the_channel(self):
        self.hear("carol", "anyone here?")
        self.hear("erin", "carol: over in other", "#other")
        self.hear("erin", "carol: yes, here")
        review = self.frame.review
        review.chat_pos = None
        for _ in range(3):
            review.step("chat", -1)
        self.assertIn("anyone here?", self.said())
        self.frame.commands.handle("/answeredby")
        self.assertIn("carol: yes, here", self.said())
        self.frame.commands.handle("/answered")
        self.assertIn("anyone here?", self.said())

    def test_answered_not_from_another_channel(self):
        self.hear("dave", "a question", "#other")
        self.hear("erin", "dave: answer")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/answered")
        self.assertEqual(self.said(), "No earlier message from dave.")

    def test_msg_counts_as_answering(self):
        self.hear("carol", "Apple, are you there?")
        self.frame.commands.handle("/unanswered")
        self.assertIn("1 question to you not answered yet", self.said())
        self.frame.commands.handle("/msg #test yes I am")
        self.frame.commands.handle("/unanswered")
        self.assertEqual(self.said(), "No questions to you waiting for an answer.")
