"""Releases 3.25 to 3.27: keeping reminders when the program closes, reminders at a
time of day and repeating ones (reminders.py), and half-typed text kept for each
channel (drafts.py)."""

import json
import time
import unittest
from dataclasses import replace
from datetime import datetime
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui import reminders
from simple_irc.ui.reminders import Reminders, Waiting, from_data, parse_clock, seconds_until
from test_window import WindowTestCase, settle


class ClockTests(unittest.TestCase):
    def test_parse_clock(self):
        for word, found in (
            ("15:30", (15, 30)),
            ("9.05", (9, 5)),
            ("3pm", (15, 0)),
            ("3:30PM", (15, 30)),
            ("12am", (0, 0)),
            ("12pm", (12, 0)),
            ("9", (9, 0)),
            ("0:00", (0, 0)),
        ):
            self.assertEqual(parse_clock(word), found, word)
        for word in ("", "24:00", "13pm", "0am", "9:60", "noon", "9:5", "1530"):
            self.assertIsNone(parse_clock(word), word)

    def test_seconds_until(self):
        now = datetime(2026, 12, 9, 14, 0, 0)
        self.assertEqual(seconds_until(15, 30, now), 90 * 60)
        self.assertEqual(seconds_until(13, 0, now), 23 * 3600, "passed today, so tomorrow")
        self.assertEqual(seconds_until(14, 0, now), 24 * 3600)

    def test_off_at_first(self):
        self.assertFalse(DEFAULT_SETTINGS.keep_reminders)
        self.assertFalse(DEFAULT_SETTINGS.keep_drafts)

    def test_damaged_kept_file(self):
        raw = [
            {"text": "tea", "due": 5, "server": "", "place": "", "every": 0},
            {"text": "hi", "due": 5, "server": "s1", "place": "#a", "every": 0},
            {"text": "", "due": 5},
            {"text": "x", "due": "soon"},
            {"text": "x", "due": 5, "server": "s1", "place": ""},
            {"text": "x", "due": 5, "every": 10},
            {"text": "x", "due": 5, "server": "s1", "place": "#a", "every": 3600},
            "junk",
        ]
        self.assertEqual([item.text for item in from_data(raw)], ["tea", "hi"])
        self.assertEqual(from_data({"not": "a list"}), [])


class TimerTestCase(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.timers = []
        patcher = mock.patch("simple_irc.ui.reminders.wx.CallLater", side_effect=self.call_later)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(lambda: reminders.path().unlink(missing_ok=True))

    def call_later(self, ms, function, item):
        timer = mock.Mock()
        self.timers.append((ms, function, item, timer))
        return timer

    def fire(self, index=-1):
        _ms, function, item, _timer = self.timers[index]
        function(item)
        settle()


class TimeOfDayAndRepeatingTests(TimerTestCase):
    def test_at_a_time_of_day(self):
        self.frame.commands.handle("/remind at 3:30 pm call mum")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("At 15:30, in "), said)
        self.assertTrue(said.endswith(", I will remind you: call mum"), said)
        self.assertLessEqual(self.timers[0][0], 24 * 3600 * 1000)
        self.frame.commands.handle("/remind at 25:00 nothing")
        self.assertEqual(self.speaker.spoken[-1], reminders.CLOCK_HELP)

    def test_repeating(self):
        self.frame.commands.handle("/remind every 1h stretch")
        self.assertEqual(self.speaker.spoken[-1], "Every 1 hour, I will remind you: stretch")
        self.fire()
        self.fire()
        self.assertEqual(sum(line.endswith("Reminder: stretch") for line in self.lines()), 2)
        self.assertEqual(len(self.frame.reminders.waiting), 1, "it stays until cancelled")
        self.assertEqual(len(self.timers), 3)
        self.frame.commands.handle("/reminders")
        self.assertIn("every 1 hour, next in", self.speaker.spoken[-1])
        self.frame.commands.handle("/reminders cancel 1")
        self.assertEqual(self.frame.reminders.waiting, [])

    def test_repeating_mistakes(self):
        self.frame.commands.handle("/remind every 30s too often")
        self.assertEqual(self.speaker.spoken[-1], reminders.EVERY_HELP)
        self.sign_in()
        self.frame.commands.handle("/later every 1h spam")
        self.assertIn("Only reminders repeat", self.speaker.spoken[-1])
        self.assertEqual(self.timers, [])

    def test_sending_at_a_time_of_day(self):
        conn = self.sign_in()
        self.frame.commands.handle("/later at 9:00 good morning")
        self.assertIn("this goes to #test: good morning", self.speaker.spoken[-1])
        conn.sent.clear()
        self.fire()
        self.assertEqual(conn.sent, ["PRIVMSG #test :good morning"])


class KeptRemindersTests(TimerTestCase):
    def keep(self, on=True):
        self.frame.settings = replace(self.frame.settings, keep_reminders=on)

    def kept(self):
        return json.loads(reminders.path().read_text(encoding="utf-8"))

    def test_nothing_kept_unless_chosen(self):
        self.frame.commands.handle("/remind 10m tea")
        self.assertFalse(reminders.path().exists())

    def test_kept_and_forgotten(self):
        self.keep()
        self.frame.commands.handle("/remind 10m tea")
        self.assertEqual([item["text"] for item in self.kept()], ["tea"])
        self.fire()
        self.assertEqual(self.kept(), [])
        self.frame.commands.handle("/remind 10m cake")
        old = self.frame.settings
        self.keep(False)
        self.frame.reminders.setting_changed(old)
        self.assertFalse(reminders.path().exists(), "switching it off keeps nothing")

    def test_closing_keeps_them(self):
        self.keep()
        self.frame.commands.handle("/remind 10m tea")
        self.frame.reminders.stop_all()
        self.assertEqual([item["text"] for item in self.kept()], ["tea"])

    def test_brought_back_on_starting(self):
        self.keep()
        now = time.time()
        conn = self.sign_in()
        sid = conn.profile.id
        items = [
            Waiting("future tea", now + 600),
            Waiting("missed tea", now - 60),
            Waiting("old hello", now - 60, sid, "#test"),
            Waiting("new hello", now + 600, sid, "#test"),
            Waiting("stretch", now - 5000, every=3600),
        ]
        reminders.path().parent.mkdir(parents=True, exist_ok=True)
        reminders.path().write_text(json.dumps([item.as_data() for item in items]), encoding="utf-8")
        conn.sent.clear()
        fresh = Reminders(self.frame)
        fresh.load_kept()
        settle()
        lines = self.lines()
        self.assertTrue(
            any(line.endswith("Reminder, due while the program was closed: missed tea") for line in lines)
        )
        self.assertTrue(
            any(line.endswith("Reminder, due while the program was closed: stretch") for line in lines)
        )
        self.assertTrue(
            any(
                "came due while the program was closed, so it was not sent: old hello" in line
                for line in lines
            )
        )
        self.assertEqual(conn.sent, [], "nothing is sent late")
        self.assertEqual([item.text for item in fresh.waiting], ["future tea", "new hello", "stretch"])
        stretch = fresh.waiting[-1]
        self.assertGreater(stretch.due, now)
        self.assertEqual(len(self.kept()), 3)
        self.frame.reminders = fresh
        self.fire(1)  # new hello: found by the server's id
        self.assertEqual(conn.sent, ["PRIVMSG #test :new hello"])

    def test_not_brought_back_unless_chosen(self):
        reminders.path().parent.mkdir(parents=True, exist_ok=True)
        reminders.path().write_text(json.dumps([Waiting("tea", time.time() - 5).as_data()]), encoding="utf-8")
        fresh = Reminders(self.frame)
        fresh.load_kept()
        self.assertEqual(fresh.waiting, [])


class DraftTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.box = self.frame.input_box

    def go(self, place):
        self.conn.switch_to(place)
        self.frame.drafts.check()

    def test_kept_for_each_channel(self):
        self.frame.settings = replace(self.frame.settings, keep_drafts=True)
        self.go("#test")
        self.box.ChangeValue("half a thou")
        self.go("#other")
        self.assertEqual(self.box.GetValue(), "", "a new place starts empty")
        self.box.ChangeValue("other words")
        self.go("#test")
        self.assertEqual(self.box.GetValue(), "half a thou")
        self.assertEqual(self.box.GetInsertionPoint(), len("half a thou"))
        self.go("#other")
        self.assertEqual(self.box.GetValue(), "other words")

    def test_off_leaves_the_box_alone(self):
        self.go("#test")
        self.box.ChangeValue("half a thou")
        self.go("#other")
        self.assertEqual(self.box.GetValue(), "half a thou")


if __name__ == "__main__":
    unittest.main()
