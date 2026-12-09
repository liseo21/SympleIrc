"""Releases 3.37 to 3.39: hushing someone, hearing how many people are in a channel
when you join, and hearing a channel's topic when you go to it (topic_on_move.py)."""

import unittest
from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings.settings_store import DEFAULT_SETTINGS, settings_from_data
from test_window import WindowTestCase, settle


class HushTests(unittest.TestCase):
    def setUp(self):
        self.conn = make_connection(FakeFrame(hushed=("Bob",)))
        registered(self.conn)

    def test_shown_not_spoken(self):
        self.conn.handle_line(":bob!u@h PRIVMSG #test :chatter")
        message = self.conn.frame.messages[-1]
        self.assertTrue(message.text.endswith("bob: chatter"))
        self.assertFalse(message.speak)
        self.assertIsNone(message.sound)

    def test_mentions_and_private_messages_still_spoken(self):
        self.conn.handle_line(f":bob!u@h PRIVMSG #test :hi {self.conn.nick}")
        self.assertTrue(self.conn.frame.messages[-1].speak)
        self.conn.handle_line(f":bob!u@h PRIVMSG {self.conn.nick} :psst")
        self.assertTrue(self.conn.frame.messages[-1].speak)
        self.conn.handle_line(":carol!u@h PRIVMSG #test :hello")
        self.assertTrue(self.conn.frame.messages[-1].speak)

    def test_kept_in_settings(self):
        self.assertEqual(settings_from_data({"hushed": ["bob", "BOB", "a b", 5]}).hushed, ("bob",))
        self.assertEqual(DEFAULT_SETTINGS.hushed, ())


class HushWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/hush")
        self.assertIn("No one is hushed", self.speaker.spoken[-1])
        self.frame.commands.handle("/hush @bob")
        self.assertIn("bob is hushed", self.speaker.spoken[-1])
        self.assertEqual(self.saved[-1].hushed, ("bob",))
        self.frame.commands.handle("/hush")
        self.assertIn("Hushed: bob.", self.speaker.spoken[-1])
        conn = self.sign_in()
        spoken = len(self.speaker.spoken)
        conn.handle_line(":bob!u@h PRIVMSG #test :quiet please")
        settle()
        self.assertEqual(len(self.speaker.spoken), spoken)
        self.assertTrue(self.lines()[-1].endswith("bob: quiet please"))
        self.frame.commands.handle("/unhush BOB")
        self.assertEqual(self.speaker.spoken[-1], "BOB is spoken again.")
        self.frame.commands.handle("/unhush bob")
        self.assertEqual(self.speaker.spoken[-1], "bob is not hushed.")
        self.frame.commands.handle("/hush #test")
        self.assertIn("Type just the nickname", self.speaker.spoken[-1])


class JoinCountTests(unittest.TestCase):
    def join(self, on):
        conn = make_connection(FakeFrame(join_count=on))
        registered(conn, ())
        conn.handle_line(f":{conn.nick}!u@h JOIN #big")
        conn.handle_line(f":srv 353 {conn.nick} = #big :{conn.nick} @bob +carol dave")
        conn.handle_line(f":srv 366 {conn.nick} #big :End")
        return conn

    def test_said_when_chosen(self):
        conn = self.join(True)
        self.assertEqual(conn.frame.messages[-1].text, "4 people in #big.")
        self.assertTrue(conn.frame.messages[-1].speak)
        conn.handle_line(f":srv 353 {conn.nick} = #big :{conn.nick} bob")
        conn.handle_line(f":srv 366 {conn.nick} #big :End")
        self.assertEqual(
            conn.frame.messages[-1].text, "4 people in #big.", "only after joining, not on /names"
        )

    def test_not_unless_chosen(self):
        conn = self.join(False)
        self.assertFalse(any("people in" in m.text for m in conn.frame.messages))
        self.assertFalse(DEFAULT_SETTINGS.join_count)


class TopicOnMoveTests(WindowTestCase):
    def test_said_on_going_back(self):
        self.frame.settings = replace(self.frame.settings, topic_on_move=True)
        conn = self.sign_in()
        conn.handle_line(":srv 332 Apple #test :Welcome to the test channel")
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.frame.topic_on_move.check()
        spoken = len(self.speaker.spoken)
        conn.switch_to("#other")
        self.frame.topic_on_move.check()
        self.assertEqual(self.speaker.spoken[-1], "No topic.")
        conn.switch_to("#test")
        self.frame.topic_on_move.check()
        self.assertEqual(self.speaker.spoken[-1], "Topic: Welcome to the test channel")
        self.assertEqual(len(self.speaker.spoken), spoken + 2)
        self.frame.topic_on_move.check()
        self.assertEqual(len(self.speaker.spoken), spoken + 2, "once")

    def test_not_on_joining_or_unless_chosen(self):
        conn = self.sign_in()
        self.frame.topic_on_move.check()
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        spoken = len(self.speaker.spoken)
        conn.switch_to("#test")
        self.frame.topic_on_move.check()
        self.assertEqual(len(self.speaker.spoken), spoken, "off at first")
        self.frame.settings = replace(self.frame.settings, topic_on_move=True)
        self.frame.topic_on_move.check()
        conn.pending_switch = "#third"  # as /join asks
        conn.handle_line(":Apple!u@h JOIN #third")
        settle()
        spoken = len(self.speaker.spoken)
        self.frame.topic_on_move.check()
        self.assertEqual(conn.channel, "#third")
        self.assertEqual(len(self.speaker.spoken), spoken, "a channel just joined says its topic anyway")


if __name__ == "__main__":
    unittest.main()
