"""Releases 3.34 to 3.36: answering private messages while away, saved phrases
(phrases.py), and quiet hours (quiet_hours.py)."""

import unittest
from datetime import datetime
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_phrases,
    clean_quiet_hours,
    settings_from_data,
)
from simple_irc.ui import quiet_hours
from test_window import WindowTestCase, settle

# ---- 3.34: the away reply ----------------------------------------------------------------------


class AwayReplyTests(unittest.TestCase):
    def away(self, reply=True):
        conn = make_connection(FakeFrame(away_reply=reply))
        registered(conn)
        conn.commands.away("Gone fishing")
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        conn.sent.clear()
        return conn

    def test_answered_once_each(self):
        conn = self.away()
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :hi")
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :hello?")
        conn.handle_line(f":carol!u@h PRIVMSG {conn.nick} :hey")
        self.assertEqual(
            conn.sent, ["NOTICE bob :I am away: Gone fishing", "NOTICE carol :I am away: Gone fishing"]
        )
        conn.handle_line(":srv 305 Apple :You are no longer marked as being away")
        conn.handle_line(":srv 306 Apple :You have been marked as being away")
        conn.sent.clear()
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :back?")
        self.assertEqual(conn.sent, ["NOTICE bob :I am away: Gone fishing"], "again after being back")

    def test_not_unless_chosen_or_away(self):
        conn = self.away(reply=False)
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :hi")
        self.assertEqual(conn.sent, [])
        conn = make_connection(FakeFrame(away_reply=True))
        registered(conn)
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :hi")
        self.assertEqual(conn.sent, [])

    def test_channel_messages_are_not_answered(self):
        conn = self.away()
        conn.handle_line(":bob!u@h PRIVMSG #test :hi Apple")
        self.assertEqual(conn.sent, [])

    def test_off_at_first(self):
        self.assertFalse(DEFAULT_SETTINGS.away_reply)


# ---- 3.35: saved phrases -------------------------------------------------------------------------


class PhraseTableTests(unittest.TestCase):
    def test_cleaned(self):
        raw = [["hi", "Hello  everyone"], ["", "Back soon"], ["HI", "again"], ["a b", "x"], ["x", ""], 5]
        self.assertEqual(clean_phrases(raw), (("hi", "Hello everyone"), ("", "Back soon")))
        self.assertEqual(len(clean_phrases([["", f"p{n}"] for n in range(20)])), 9)
        self.assertEqual(settings_from_data({"phrases": [["", "yo"]]}).phrases, (("", "yo"),))

    def test_keys(self):
        for n in range(1, 10):
            self.assertIn((f"Alt+Shift+{n}", f"/phrase {n}", ""), DEFAULT_KEYS)
            self.assertIsNone(refused(f"Alt+Shift+{n}"))


class PhraseWindowTests(WindowTestCase):
    def test_saving_and_using(self):
        self.frame.commands.handle("/phrase")
        self.assertIn("You have no saved phrases", self.speaker.spoken[-1])
        self.frame.commands.handle("/phrase add hi = Hello everyone, welcome!")
        self.assertEqual(self.speaker.spoken[-1], "Saved as phrase 1, hi. Alt+Shift+1 puts it in.")
        self.frame.commands.handle("/phrase add Back in 5 = five minutes")
        self.assertEqual(self.frame.settings.phrases[1], ("", "Back in 5 = five minutes"))
        self.assertEqual(self.saved[-1].phrases, self.frame.settings.phrases)
        self.frame.commands.handle("/phrase")
        self.assertIn("1, hi: Hello everyone, welcome!. 2, Back in 5 = five minutes", self.speaker.spoken[-1])
        self.frame.commands.handle("/phrase 2")
        self.assertEqual(self.frame.input_box.GetValue(), "Back in 5 = five minutes")
        self.frame.commands.handle("/phrase HI")
        self.assertEqual(self.frame.input_box.GetValue(), "Hello everyone, welcome!")
        self.assertEqual(self.speaker.spoken[-1], "Hello everyone, welcome!")
        self.frame.commands.handle("/phrase add hi = again")
        self.assertIn("already called hi", self.speaker.spoken[-1])
        self.frame.commands.handle("/phrase remove 1")
        self.assertEqual(self.speaker.spoken[-1], "Took away: Hello everyone, welcome!")
        self.frame.commands.handle("/phrase 5")
        self.assertIn("There is no phrase 5", self.speaker.spoken[-1])

    def test_at_most_nine(self):
        for n in range(9):
            self.frame.commands.handle(f"/phrase add p{n}")
        self.frame.commands.handle("/phrase add ten")
        self.assertIn("You have 9 phrases already", self.speaker.spoken[-1])


# ---- 3.36: quiet hours --------------------------------------------------------------------------


class QuietHoursTests(unittest.TestCase):
    def test_is_quiet(self):
        at = lambda h, m=0: datetime(2026, 12, 9, h, m)  # noqa: E731
        self.assertTrue(quiet_hours.is_quiet("22:00-07:00", at(23)))
        self.assertTrue(quiet_hours.is_quiet("22:00-07:00", at(6, 59)))
        self.assertFalse(quiet_hours.is_quiet("22:00-07:00", at(7)))
        self.assertFalse(quiet_hours.is_quiet("22:00-07:00", at(12)))
        self.assertTrue(quiet_hours.is_quiet("13:00-14:30", at(14, 0)))
        self.assertFalse(quiet_hours.is_quiet("13:00-14:30", at(14, 30)))
        self.assertFalse(quiet_hours.is_quiet("", at(23)))

    def test_cleaned(self):
        self.assertEqual(clean_quiet_hours("22:00-07:00"), "22:00-07:00")
        for bad in ("", "25:00-07:00", "7:00-8:00", "22:00-22:00", 5, "junk"):
            self.assertEqual(clean_quiet_hours(bad), "", bad)


class QuietHoursWindowTests(WindowTestCase):
    def test_setting_and_hearing(self):
        self.frame.commands.handle("/quiethours")
        self.assertIn("No quiet hours are set", self.speaker.spoken[-1])
        self.frame.commands.handle("/quiethours 10pm 7am")
        self.assertEqual(self.speaker.spoken[-1], "Quiet hours are now from 22:00 to 07:00, every day.")
        self.assertEqual(self.saved[-1].quiet_hours, "22:00-07:00")
        self.frame.commands.handle("/quiethours 9 9")
        self.assertIn("two different times", self.speaker.spoken[-1])
        conn = self.sign_in()
        with mock.patch.object(quiet_hours, "is_quiet", return_value=True):
            spoken = len(self.speaker.spoken)
            conn.handle_line(":bob!u@h PRIVMSG #test :ordinary")
            settle()
            self.assertEqual(len(self.speaker.spoken), spoken, "not spoken in quiet hours")
            conn.handle_line(":bob!u@h PRIVMSG #test :hello Apple")
            settle()
            self.assertIn("hello Apple", self.speaker.spoken[-1], "a mention still is")
        self.frame.commands.handle("/quiethours off")
        self.assertEqual(self.frame.settings.quiet_hours, "")
        conn.handle_line(":bob!u@h PRIVMSG #test :no quiet hours")
        settle()
        self.assertIn("no quiet hours", self.speaker.spoken[-1])


if __name__ == "__main__":
    unittest.main()
