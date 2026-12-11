"""Releases 4.69 to 4.71: the reading keys skipping hushed people (skip_hushed),
/ago at a time of day, and asking before sending in a channel of more than 500
people (ask_big). The two choices are off at first."""

from dataclasses import replace
from datetime import datetime, timedelta

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.typed_commands import since_clock
from test_window import WindowTestCase, settle


class HushedClockBigTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def said(self):
        return self.speaker.spoken[-1]

    def enter(self, text):
        self.frame.input_box.SetValue(text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()

    def test_skip_hushed(self):
        review = self.frame.review
        for who in ("carol", "dave"):
            review.record(f"{who}: hi", True, False, who=who, where=(self.conn, "#test"))
        self.frame.commands.handle("/hush dave")
        review.step("chat", -1)
        self.assertEqual(self.said(), "dave: hi")  # off at first
        review.step("chat", 1)
        self.frame.settings = replace(self.frame.settings, skip_hushed=True)
        review.step("chat", -1)
        self.assertEqual(self.said(), "carol: hi")

    def test_since_clock(self):
        now = datetime(2026, 12, 11, 15, 0)
        self.assertEqual(since_clock("at 14:00", now), 3600)
        self.assertEqual(since_clock("at 3pm", now), 0)
        self.assertEqual(since_clock("at 16:00", now), 23 * 3600)  # yesterday
        self.assertIsNone(since_clock("at soon", now))
        self.assertIsNone(since_clock("10m", now))

    def big_channel(self):
        names = " ".join(f"p{n}" for n in range(600))
        self.conn.handle_line(f":srv 353 Apple = #test :{names}")
        self.conn.handle_line(":srv 366 Apple #test :End")
        settle()

    def test_ask_big_off_at_first(self):
        self.big_channel()
        self.enter("hello everyone")
        self.assertIn("PRIVMSG #test :hello everyone", self.conn.sent)

    def test_ask_big(self):
        self.frame.settings = replace(self.frame.settings, ask_big=True)
        self.enter("small hello")
        self.assertIn("PRIVMSG #test :small hello", self.conn.sent)
        self.big_channel()
        self.conn.sent.clear()
        self.enter("hello everyone")
        self.assertEqual(self.conn.sent, [])
        self.assertRegex(self.lines()[-1], r"#test has \d+ people\. Press Enter again to send it\.")
        self.assertEqual(self.frame.input_box.GetValue(), "hello everyone")
        self.enter("hello everyone")
        self.assertIn("PRIVMSG #test :hello everyone", self.conn.sent)


class AgoAtTests(WindowTestCase):
    def said(self):
        return self.speaker.spoken[-1]

    def test_ago_at(self):
        review = self.frame.review
        now = datetime.now()
        review.record("carol: older", True, False, now - timedelta(hours=3), "carol")
        review.record("carol: newer", True, False, now - timedelta(minutes=1), "carol")
        clock = (now - timedelta(minutes=30)).strftime("%H:%M")
        self.frame.commands.handle(f"/ago at {clock}")
        self.assertEqual(self.said(), "carol: newer")
        self.frame.commands.handle("/ago at teatime")
        self.assertIn("Usage: /ago at and a time of day.", self.said())
