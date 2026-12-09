"""Releases 3.22 to 3.24: words said another way (say_as.py), reminders and
sending later (reminders.py), and mention words for one channel (channel_words.py)."""

import time
import unittest
from dataclasses import replace
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.settings import say_as
from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_place_mentions,
    place_words,
    settings_from_data,
    with_channel_renamed,
    with_place_words,
)
from simple_irc.ui.reminders import how_long, parse_time
from test_window import WindowTestCase, settle

# ---- 3.22: words said another way ------------------------------------------------------------


class SayAsTests(unittest.TestCase):
    PAIRS = (("ty", "thank you"), ("xX_dragon_Xx", "dragon"), ("brb", ""))

    def test_whole_words_in_any_case(self):
        text = "xX_dragon_Xx: TY! brb, typing"
        self.assertEqual(say_as.apply(self.PAIRS, text), "dragon: thank you! , typing")

    def test_nothing_chosen_changes_nothing(self):
        self.assertEqual(say_as.apply((), "ty"), "ty")

    def test_parsing_and_cleaning(self):
        self.assertEqual(say_as.parse_line("  ty  =  thank   you "), ("ty", "thank you"))
        self.assertIsNone(say_as.parse_line("no equals sign"))
        self.assertIsNone(say_as.parse_line(" = nothing before"))
        typed = "ty = thanks\nnot a pair\nTY = thank you\nbrb ="
        self.assertEqual(say_as.clean(typed), (("TY", "thank you"), ("brb", "")))
        self.assertEqual(say_as.clean([["a", "b"], ["bad"], 5, ["c", 3]]), (("a", "b"),))
        self.assertEqual(say_as.clean(say_as.as_text(self.PAIRS)), self.PAIRS)

    def test_with_pair(self):
        pairs = say_as.with_pair(self.PAIRS, "TY", "thanks")
        self.assertEqual(pairs[-1], ("TY", "thanks"))
        self.assertEqual(len(pairs), 3)
        self.assertEqual(say_as.with_pair(pairs, "ty", None), (("xX_dragon_Xx", "dragon"), ("brb", "")))

    def test_kept_in_the_settings_file(self):
        loaded = settings_from_data({"say_as": [["ty", "thank you"], "junk"]})
        self.assertEqual(loaded.say_as, (("ty", "thank you"),))
        self.assertEqual(DEFAULT_SETTINGS.say_as, ())


class SayAsWindowTests(WindowTestCase):
    def test_only_speech_changes(self):
        conn = self.sign_in()
        self.frame.commands.handle("/sayas bob = Robert")
        self.assertEqual(self.speaker.spoken[-1], "bob is now said as Robert.")
        self.assertEqual(self.saved[-1].say_as, (("bob", "Robert"),))
        conn.handle_line(":bob!u@h PRIVMSG #test :hello from bob")
        settle()
        self.assertTrue(self.lines()[-1].endswith("bob: hello from bob"), "the message keeps the name")
        self.assertIn("Robert: hello from Robert", self.speaker.spoken[-1])

    def test_listing_and_removing(self):
        self.frame.commands.handle("/sayas")
        self.assertIn("No words are said another way", self.speaker.spoken[-1])
        self.frame.commands.handle("/sayas brb =")
        self.frame.commands.handle("/sayas")
        self.assertEqual(self.speaker.spoken[-1], "1 said another way: brb as nothing.")
        self.frame.commands.handle("/sayas remove BRB")
        self.assertEqual(self.speaker.spoken[-1], "BRB is said as written again.")
        self.assertEqual(self.frame.settings.say_as, ())
        self.frame.commands.handle("/sayas remove brb")
        self.assertIn("is not on the list", self.speaker.spoken[-1])
        self.frame.commands.handle("/sayas just words")
        self.assertEqual(self.speaker.spoken[-1], say_as.USAGE)


# ---- 3.23: reminders and sending later --------------------------------------------------------


class TimeTests(unittest.TestCase):
    def test_parse_time(self):
        for word, seconds in (("10m", 600), ("1h30m", 5400), ("90s", 90), ("10", 600), ("24h", 86400)):
            self.assertEqual(parse_time(word), seconds, word)
        for word in ("", "0", "25h", "ten", "5x", "h", "1.5h"):
            self.assertIsNone(parse_time(word), word)

    def test_how_long(self):
        self.assertEqual(how_long(600), "10 minutes")
        self.assertEqual(how_long(5400), "1 hour and 30 minutes")
        self.assertEqual(how_long(61), "1 minute and 1 second")
        self.assertEqual(how_long(0.2), "1 second")


class ReminderWindowTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.timers = []
        patcher = mock.patch("simple_irc.ui.reminders.wx.CallLater", side_effect=self.call_later)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call_later(self, ms, function, item):
        timer = mock.Mock()
        self.timers.append((ms, function, item, timer))
        return timer

    def fire(self, index=0):
        _ms, function, item, _timer = self.timers[index]
        function(item)
        settle()

    def test_a_reminder(self):
        self.frame.commands.handle("/remind 10m check the oven")
        self.assertEqual(self.speaker.spoken[-1], "In 10 minutes, I will remind you: check the oven")
        self.assertEqual(self.timers[0][0], 600_000)
        self.fire()
        self.assertTrue(self.lines()[-1].endswith("Reminder: check the oven"))
        self.assertEqual(self.frame.reminders.waiting, [])

    def test_mistakes(self):
        self.frame.commands.handle("/remind")
        self.assertIn("Usage: /remind", self.speaker.spoken[-1])
        self.frame.commands.handle("/remind soon check")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])
        self.frame.commands.handle("/later 5m hi")
        self.assertIn("Go to a channel", self.speaker.spoken[-1])
        self.assertEqual(self.timers, [])

    def test_sending_later(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/later 5m see you soon")
        self.assertEqual(self.speaker.spoken[-1], "In 5 minutes, this goes to #test: see you soon")
        self.assertEqual(conn.sent, [])
        self.fire()
        self.assertEqual(conn.sent, ["PRIVMSG #test :see you soon"])
        self.assertTrue(self.lines()[-1].endswith("You: see you soon"))
        self.assertEqual(self.speaker.spoken[-1], "Sent your message for later to #test.")

    def test_not_sent_after_leaving(self):
        conn = self.sign_in()
        self.frame.commands.handle("/later 5m see you soon")
        conn.handle_line(f":{conn.nick}!u@h PART #test")
        conn.sent.clear()
        self.fire()
        self.assertEqual(conn.sent, [])
        self.assertIn("was not sent, as you are no longer in #test", self.lines()[-1])

    def test_listing_and_cancelling(self):
        self.frame.commands.handle("/reminders")
        self.assertIn("Nothing is waiting", self.speaker.spoken[-1])
        self.frame.commands.handle("/remind 10m one")
        self.frame.commands.handle("/remind 1h two")
        self.frame.commands.handle("/reminders")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("2 waiting: 1, reminder in "), said)
        self.assertIn("2, reminder in 1 hour: two", said)
        self.frame.commands.handle("/reminders cancel 1")
        self.assertEqual(self.speaker.spoken[-1], "Cancelled: one")
        self.timers[0][3].Stop.assert_called_once()
        self.fire(0)  # a cancelled one that fires anyway does nothing
        self.assertFalse(any("Reminder: one" in line for line in self.lines()))
        self.frame.commands.handle("/reminders cancel 5")
        self.assertIn("There is no number 5", self.speaker.spoken[-1])
        self.frame.commands.handle("/reminders cancel all")
        self.assertEqual(self.frame.reminders.waiting, [])

    def test_the_due_time_is_said(self):
        self.frame.commands.handle("/remind 90s tea")
        item = self.frame.reminders.waiting[0]
        self.assertLessEqual(item.due - time.monotonic(), 90)
        self.assertEqual(item.describe(), "reminder in 1 minute and 30 seconds: tea")


# ---- 3.24: mention words for one channel ---------------------------------------------------------


class PlaceWordsTests(unittest.TestCase):
    def test_table(self):
        table = with_place_words((), "s1", "#Work", ("deploy", "build"))
        self.assertEqual(table, (("s1", "#work", "deploy, build"),))
        self.assertEqual(place_words(table, "s1", "#WORK"), ("deploy", "build"))
        self.assertEqual(place_words(table, "s2", "#work"), ())
        self.assertEqual(with_place_words(table, "s1", "#work", ()), ())

    def test_cleaned_from_the_file(self):
        raw = [["s1", "#Work", "deploy,, build"], ["s1", "#x", ""], ["bad"], ["s1", "", "a"]]
        self.assertEqual(clean_place_mentions(raw), (("s1", "#work", "deploy, build"),))

    def test_follow_a_renamed_channel(self):
        settings = replace(DEFAULT_SETTINGS, place_mentions=(("s1", "#work", "deploy"),))
        changed = with_channel_renamed(settings, "s1", "#work", "#jobs")
        self.assertEqual(changed.place_mentions, (("s1", "#jobs", "deploy"),))

    def test_only_mentions_in_that_channel(self):
        conn = make_connection(FakeFrame(), id="s1")
        conn.frame.settings = replace(conn.frame.settings, place_mentions=(("s1", "#test", "deploy"),))
        registered(conn, ("#test", "#other"))
        conn.handle_line(":bob!u@h PRIVMSG #test :time to deploy")
        conn.handle_line(":bob!u@h PRIVMSG #other :time to deploy")
        self.assertEqual([m.mention for m in conn.frame.messages], [True, False])

    def test_key(self):
        self.assertIn(("Ctrl+Shift+F6", "/channelwords ...", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Ctrl+Shift+F6"))


class ChannelWordsWindowTests(WindowTestCase):
    def test_adding_saying_and_removing(self):
        self.sign_in()
        self.frame.commands.handle("/channelwords")
        self.assertEqual(
            self.speaker.spoken[-1],
            "#test has no mention words of its own. /channelwords and words adds some.",
        )
        self.frame.commands.handle("/channelwords deploy, build")
        self.assertEqual(self.speaker.spoken[-1], "In #test, these also count as mentions: deploy, build.")
        self.assertEqual(self.saved[-1].place_mentions, (("loc1", "#test", "deploy, build"),))
        self.frame.commands.handle("/channelwords remove deploy")
        self.assertEqual(self.speaker.spoken[-1], "Taken away. #test's words: build.")
        self.frame.commands.handle("/channelwords remove tea")
        self.assertIn("not one of #test's words", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelwords off")
        self.assertEqual(self.frame.settings.place_mentions, ())

    def test_needs_a_channel(self):
        self.frame.commands.handle("/channelwords tea")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])


if __name__ == "__main__":
    unittest.main()
