"""Releases 4.49 to 4.51: asking before "join #python" goes out without its slash
(forgot_slash), the reading keys skipping bots (skip_bots), and saying how long
ago each message came (say_ago). All are off at first."""

from dataclasses import replace
from datetime import datetime, timedelta

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.review_buffer import short_ago
from test_window import WindowTestCase, settle


class ForgotSlashTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def enter(self, text):
        box = self.frame.input_box
        box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def sent_messages(self):
        return [line for line in self.conn.sent if line.startswith("PRIVMSG")]

    def test_off_at_first_sends_it(self):
        self.assertFalse(self.frame.settings.forgot_slash)
        self.enter("join #python")
        self.assertEqual(self.sent_messages(), ["PRIVMSG #test :join #python"])

    def test_asks_and_keeps_it_then_enter_again_sends(self):
        self.frame.settings = replace(self.frame.settings, forgot_slash=True)
        self.enter("join #python")
        self.assertEqual(self.sent_messages(), [])
        self.assertEqual(self.frame.input_box.GetValue(), "join #python")
        self.assertIn("That looks like the /join command. Press Enter again", self.speaker.spoken[-1])
        self.enter("join #python")
        self.assertEqual(self.sent_messages(), ["PRIVMSG #test :join #python"])

    def test_ordinary_words_are_sent(self):
        self.frame.settings = replace(self.frame.settings, forgot_slash=True)
        self.enter("join us later")
        self.enter("hello there")
        self.assertEqual(self.sent_messages(), ["PRIVMSG #test :join us later", "PRIVMSG #test :hello there"])

    def test_msg_with_words(self):
        self.frame.settings = replace(self.frame.settings, forgot_slash=True)
        self.enter("msg bob hi")
        self.assertEqual(self.sent_messages(), [])
        self.assertIn("/msg", self.speaker.spoken[-1])


class BotsAndAgoTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.members.set_bot("helper")
        review = self.frame.review
        now = datetime.now()
        for minutes, who, text in (
            (10, "bob", "bob: first"),
            (5, "helper", "helper: beep"),
            (2, "carol", "carol: last"),
        ):
            review.record(text, True, False, now - timedelta(minutes=minutes), who, (self.conn, "#test"))

    def said(self):
        return self.speaker.spoken[-1]

    def test_off_at_first_bots_are_read(self):
        review = self.frame.review
        review.step("chat", -1)
        review.step("chat", -1)
        self.assertEqual(self.said(), "helper: beep")

    def test_skip_bots(self):
        self.frame.settings = replace(self.frame.settings, skip_bots=True)
        review = self.frame.review
        review.step("chat", -1)
        self.assertEqual(self.said(), "carol: last")
        review.step("chat", -1)
        self.assertEqual(self.said(), "bob: first")

    def test_say_ago(self):
        self.frame.settings = replace(self.frame.settings, say_ago=True)
        self.frame.review.step("chat", -1)
        self.assertEqual(self.said(), "carol: last. 2 minutes ago.")

    def test_short_ago(self):
        now = datetime(2026, 12, 11, 12, 0)
        self.assertEqual(short_ago(now - timedelta(seconds=20), now), "Just now")
        self.assertEqual(short_ago(now - timedelta(minutes=1), now), "1 minute ago")
        self.assertEqual(short_ago(now - timedelta(hours=3, minutes=5), now), "3 hours ago")
        self.assertEqual(short_ago(now - timedelta(days=2), now), "2 days ago")
