"""Releases 4.18 to 4.20: the time every hour, /days and /pomodoro, in time_tools.py."""

import unittest
from dataclasses import replace
from datetime import date, datetime
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.time_tools import days_text, hour_words, parse_date, until_next_hour
from test_window import WindowTestCase, settle

TODAY = date(2026, 12, 10)  # a Thursday


class HourWordsTests(unittest.TestCase):
    def test_words(self):
        self.assertEqual(hour_words(0), "It is midnight.")
        self.assertEqual(hour_words(9), "It is 9 AM.")
        self.assertEqual(hour_words(12), "It is noon.")
        self.assertEqual(hour_words(15), "It is 3 PM.")

    def test_until_next_hour(self):
        self.assertEqual(until_next_hour(datetime(2026, 12, 10, 14, 59, 30)), 31)
        self.assertEqual(until_next_hour(datetime(2026, 12, 10, 23, 0, 0)), 3601)


class HourChimeTests(WindowTestCase):
    def test_off_at_first(self):
        self.assertFalse(self.frame.settings.hourly_time)
        self.assertIsNone(self.frame.hour_chime.timer)

    def test_says_the_time_and_carries_on(self):
        chime = self.frame.hour_chime
        self.frame.settings = replace(self.frame.settings, hourly_time=True)
        chime.apply_setting()
        self.assertTrue(chime.timer and chime.timer.IsRunning())
        with mock.patch("simple_irc.ui.time_tools.datetime") as fake:
            fake.now.return_value = datetime(2026, 12, 10, 15, 0, 1)
            chime.chime()
        self.assertEqual(self.speaker.spoken[-1], "It is 3 PM.")
        self.assertTrue(chime.timer and chime.timer.IsRunning(), "the next hour is waited for")
        self.frame.settings = replace(self.frame.settings, hourly_time=False)
        chime.apply_setting()
        self.assertIsNone(chime.timer)

    def test_quiet(self):
        chime = self.frame.hour_chime
        for quiet in ({"quiet_mode": True}, {"quiet_hours": "00:00-23:59"}):
            self.frame.settings = replace(
                self.frame.settings, hourly_time=True, quiet_mode=False, quiet_hours=""
            )
            self.frame.settings = replace(self.frame.settings, **quiet)
            before = len(self.speaker.spoken)
            chime.chime()
            self.assertEqual(len(self.speaker.spoken), before, quiet)
            if chime.timer:
                chime.timer.Stop()

    def test_check_box_on_notifications_tab(self):
        from simple_irc.ui.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self.frame, self.frame.settings)
        try:
            self.assertFalse(dialog.hourly_time_box.GetValue())
            dialog.hourly_time_box.SetValue(True)
            self.assertTrue(dialog.get_settings().hourly_time)
        finally:
            dialog.Destroy()


class DaysTests(unittest.TestCase):
    def test_dates(self):
        for typed, said in (
            ("25 dec", "15 days until Friday 25 December, or 2 weeks and 1 day."),
            ("Dec 25", "15 days until Friday 25 December, or 2 weeks and 1 day."),
            ("25th December", "15 days until Friday 25 December, or 2 weeks and 1 day."),
            ("25/12", "15 days until Friday 25 December, or 2 weeks and 1 day."),
            ("1 jan", "22 days until Friday 1 January 2027, or 3 weeks and 1 day."),
            ("25 december 2027", "380 days until Saturday 25 December 2027."),
            ("10 dec", "Thursday 10 December is today."),
            ("11 dec", "Friday 11 December is tomorrow."),
            ("1/1/2026", "Thursday 1 January was 343 days ago."),
            ("", "21 days until Thursday 31 December, or 3 weeks."),
        ):
            with self.subTest(typed):
                self.assertEqual(days_text(typed, TODAY), said)

    def test_not_dates(self):
        for typed in ("31 feb", "soon", "13/13", "25 smarch"):
            with self.subTest(typed):
                self.assertIsNone(parse_date(typed, TODAY))
                self.assertTrue(days_text(typed, TODAY).startswith("Usage: /days"))


class DaysCommandTests(WindowTestCase):
    def test_command(self):
        with mock.patch("simple_irc.ui.time_tools.date") as fake:
            fake.today.return_value = TODAY
            fake.side_effect = date
            self.frame.commands.handle("/days 25 dec")
        self.assertEqual(self.speaker.spoken[-1], "15 days until Friday 25 December, or 2 weeks and 1 day.")


class PomodoroTests(WindowTestCase):
    def tearDown(self):
        timer = self.frame.pomodoro.timer
        if timer:
            timer.Stop()
        super().tearDown()

    def test_start_hear_and_stop(self):
        say = lambda: self.speaker.spoken[-1]  # noqa: E731
        self.frame.commands.handle("/pomodoro")
        self.assertIn("No pomodoro is running.", say())
        self.frame.commands.handle("/pomodoro start")
        self.assertEqual(say(), "Pomodoro started: 25 minutes of work, then 5 minutes of break.")
        self.frame.commands.handle("/pomodoro")
        self.assertEqual(say(), "Work: 25 minutes left. 0 rounds done.")
        self.frame.commands.handle("/pomodoro stop")
        self.assertEqual(say(), "Pomodoro stopped, after 0 rounds.")
        self.frame.commands.handle("/pomodoro stop")
        self.assertEqual(say(), "No pomodoro is running.")

    def test_own_minutes_and_wrong_ones(self):
        self.frame.commands.handle("/pomodoro 50 10")
        self.assertEqual(
            self.speaker.spoken[-1], "Pomodoro started: 50 minutes of work, then 10 minutes of break."
        )
        self.frame.commands.handle("/pomodoro 40")
        self.assertEqual(
            self.speaker.spoken[-1], "Pomodoro started: 40 minutes of work, then 5 minutes of break."
        )
        self.frame.commands.handle("/pomodoro 500 5")
        self.assertIn("Work can be 1 to 180 minutes", self.speaker.spoken[-1])
        self.frame.commands.handle("/pomodoro later")
        self.assertIn("Usage: /pomodoro", self.speaker.spoken[-1])

    def test_changes_with_a_sound_and_a_word(self):
        pomodoro = self.frame.pomodoro
        self.frame.commands.handle("/pomodoro start")
        with mock.patch.object(self.frame, "play_sound") as sound:
            pomodoro.change()
            settle()
            self.assertEqual(self.speaker.spoken[-1], "Break time: 5 minutes. Round 1 done.")
            self.assertFalse(pomodoro.working)
            pomodoro.change()
            settle()
            self.assertEqual(self.speaker.spoken[-1], "Back to work: 25 minutes.")
            self.assertTrue(pomodoro.working)
        self.assertEqual(sound.call_args_list, [mock.call("notify"), mock.call("notify")])
        self.frame.commands.handle("/pomodoro")
        self.assertEqual(self.speaker.spoken[-1], "Work: 25 minutes left. 1 round done.")
