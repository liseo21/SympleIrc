"""Releases 3.81 to 3.83: /topicwho, /count and /stopwatch."""

import time
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui import topic_count_stopwatch
from test_window import WindowTestCase, settle


class TopicWhoTests(WindowTestCase):
    def test_from_the_server_and_a_change(self):
        conn = self.sign_in()
        self.frame.commands.handle("/topicwho")
        self.assertEqual(self.speaker.spoken[-1], "The server has not said who set the topic of #test.")
        stamp = int(time.time()) - 3 * 86400
        conn.handle_line(f":irc.test 333 {conn.nick} #test alice!a@host {stamp}")
        settle()
        self.frame.commands.handle("/topicwho")
        self.assertRegex(self.speaker.spoken[-1], r"^The topic of #test was set by alice, 72 hours.* ago\.$")
        conn.handle_line(":carol!c@h TOPIC #test :new things")
        settle()
        self.frame.commands.handle("/topicwho")
        self.assertRegex(
            self.speaker.spoken[-1], r"^The topic of #test was set by carol, \d+ seconds? ago\.$"
        )


class CountTests(WindowTestCase):
    def test_count(self):
        conn = self.sign_in()
        for line in (":carol!c@h PRIVMSG #test :Apple pie, apple tart", ":dave!d@h PRIVMSG #test :an apple"):
            conn.handle_line(line)
        conn.handle_line(":dave!d@h PRIVMSG #test :pineapples are not counted")
        settle()
        self.frame.commands.handle("/count apple")
        said = self.speaker.spoken[-1]
        self.assertRegex(
            said, r"^apple came up 4 times in the latest \d+ messages in #test, most from carol, 2 times\.$"
        )
        self.frame.commands.handle("/count banana")
        self.assertRegex(self.speaker.spoken[-1], r"^banana is not in the latest \d+ messages in #test\.$")
        self.frame.commands.handle("/count")
        self.assertEqual(self.speaker.spoken[-1], "Usage: /count and a word, such as /count apple.")


class StopwatchTests(WindowTestCase):
    def test_stopwatch(self):
        handle = self.frame.commands.handle
        handle("/stopwatch stop")
        self.assertEqual(self.speaker.spoken[-1], "The stopwatch is not running.")
        with mock.patch.object(topic_count_stopwatch.time, "monotonic", return_value=1000.0):
            handle("/stopwatch")
        self.assertEqual(self.speaker.spoken[-1], "Stopwatch started.")
        with mock.patch.object(topic_count_stopwatch.time, "monotonic", return_value=1090.0):
            handle("/stopwatch")
            self.assertEqual(self.speaker.spoken[-1], "Stopwatch: 1 minute and 30 seconds.")
            handle("/stopwatch stop")
        self.assertEqual(self.speaker.spoken[-1], "Stopwatch stopped at 1 minute and 30 seconds.")
        handle("/stopwatch go")
        self.assertIn("Usage", self.speaker.spoken[-1])
