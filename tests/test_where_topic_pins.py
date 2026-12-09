"""Releases 3.54 to 3.56: where you are (/where), the topic before it changed
(/oldtopic) and favourite channels (/pin), in where_pins.py."""

import unittest
from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_pinned,
    settings_from_data,
    with_channel_renamed,
)
from test_window import WindowTestCase, settle


class WhereTests(WindowTestCase):
    def test_where(self):
        self.frame.commands.handle("/where")
        self.assertEqual(self.speaker.spoken[-1], "The status window of Local, not connected.")
        conn = self.sign_in()
        self.frame.commands.handle("/where")
        self.assertEqual(self.speaker.spoken[-1], "#test on Local, 3 people.")
        self.frame.commands.handle("/snooze 30m")
        self.frame.commands.handle("/channelnote bring snacks")
        self.frame.commands.handle("/pin")
        self.frame.commands.handle("/where")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("#test on Local, 3 people, snoozed until "), said)
        self.assertTrue(said.endswith("it has a note, /channelnote says it, a favourite."), said)
        conn.handle_line(":bob!u@h PRIVMSG Apple :psst")
        conn.switch_to("bob")
        settle()
        self.frame.commands.handle("/where")
        self.assertEqual(self.speaker.spoken[-1], "bob on Local, a private conversation.")


class OldTopicTests(WindowTestCase):
    def test_old_topic(self):
        self.frame.commands.handle("/oldtopic")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/oldtopic")
        self.assertEqual(self.speaker.spoken[-1], "The topic of #test has not changed since you joined.")
        conn.handle_line(":srv 332 Apple #test :Welcome all")
        conn.handle_line(":bob!u@h TOPIC #test :Meeting at noon")
        settle()
        self.frame.commands.handle("/oldtopic")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("Before bob changed it "), said)
        self.assertTrue(said.endswith(" ago, the topic was: Welcome all"), said)
        conn.handle_line(":carol!u@h TOPIC #test :Meeting at noon")  # the same: not a change
        settle()
        self.frame.commands.handle("/oldtopic")
        self.assertTrue(self.speaker.spoken[-1].startswith("Before bob changed it "))


class PinTableTests(unittest.TestCase):
    def test_cleaning_and_renaming(self):
        self.assertEqual(DEFAULT_SETTINGS.pinned, ())
        self.assertEqual(
            clean_pinned([["s1", "#A", "x"], ["s1", "#a", "pin"], ["", "#b", "pin"], "junk"]),
            (("s1", "#a", "pin"),),
        )
        self.assertEqual(settings_from_data({"pinned": [["s1", "#a", "pin"]]}).pinned, (("s1", "#a", "pin"),))
        settings = replace(DEFAULT_SETTINGS, pinned=(("s1", "#old", "pin"),))
        self.assertEqual(
            with_channel_renamed(settings, "s1", "#old", "#new").pinned, (("s1", "#new", "pin"),)
        )


class PinWindowTests(WindowTestCase):
    def test_pins(self):
        self.frame.commands.handle("/pinned")
        self.assertIn("You have no favourites", self.speaker.spoken[-1])
        self.frame.commands.handle("/pinned next")
        self.assertIn("None of your favourites is open", self.speaker.spoken[-1])
        conn = self.sign_in()
        for name in ("#second", "#third"):
            conn.handle_line(f":Apple!u@h JOIN {name}")
        settle()
        conn.switch_to("#test")
        self.frame.commands.handle("/pin")
        self.assertIn("#test is a favourite", self.speaker.spoken[-1])
        self.frame.commands.handle("/pin")
        self.assertIn("already a favourite", self.speaker.spoken[-1])
        self.frame.commands.handle("/pinned next")
        self.assertEqual(self.speaker.spoken[-1], "#test is your only open favourite.")
        conn.switch_to("#third")
        self.frame.commands.handle("/pin")
        conn.switch_to("#second")
        self.frame.commands.handle("/pinned next")
        self.assertEqual(self.speaker.spoken[-1], "Now talking in Local, #test.")
        self.assertEqual(conn.channel, "#test")
        self.frame.commands.handle("/pinned next")
        self.assertEqual(conn.channel, "#third")
        self.frame.commands.handle("/pinned next")
        self.assertEqual(conn.channel, "#test")
        self.frame.commands.handle("/pinned")
        self.assertEqual(self.speaker.spoken[-1], "2 favourites: #test on Local, #third on Local.")
        self.assertEqual(self.saved[-1].pinned, (("loc1", "#test", "pin"), ("loc1", "#third", "pin")))
        self.frame.commands.handle("/unpin")
        self.assertEqual(self.speaker.spoken[-1], "#test is no longer a favourite.")
        self.frame.commands.handle("/unpin")
        self.assertEqual(self.speaker.spoken[-1], "#test is not a favourite.")

    def test_keys(self):
        for key, command in (("Alt+Shift+W", "/where"), ("Alt+Shift+P", "/pinned next")):
            self.assertIn((key, command, ""), DEFAULT_KEYS)
            self.assertIsNone(refused(key))
