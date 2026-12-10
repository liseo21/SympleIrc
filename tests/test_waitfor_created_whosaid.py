"""Releases 3.92 to 3.94: /waitfor, /created and /whosaid."""

import time

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.network.irc_events import created_text, long_ago
from test_window import WindowTestCase, settle


class WaitForTests(WindowTestCase):
    def test_once(self):
        conn = self.sign_in()
        self.frame.commands.handle("/waitfor carol")
        self.assertEqual(
            self.speaker.spoken[-1], "Waiting for carol. You will hear when they next say something on Local."
        )
        conn.handle_line(":dave!d@h PRIVMSG #test :not her")
        conn.handle_line(":carol!c@h PRIVMSG #test :hi all")
        settle()
        alerts = [line for line in self.lines() if "as you waited for" in line]
        self.assertEqual(len(alerts), 1)
        self.assertIn("carol has spoken, in #test, as you waited for.", alerts[0])
        conn.handle_line(":carol!c@h PRIVMSG #test :again")
        settle()
        self.assertEqual(len([line for line in self.lines() if "as you waited for" in line]), 1, "only once")

    def test_list_and_stop(self):
        self.sign_in()
        self.frame.commands.handle("/waitfor")
        self.assertTrue(self.speaker.spoken[-1].startswith("You are not waiting for anyone."))
        self.frame.commands.handle("/waitfor carol")
        self.frame.commands.handle("/waitfor")
        self.assertEqual(self.speaker.spoken[-1], "Waiting for carol.")
        self.frame.commands.handle("/waitfor stop")
        self.assertEqual(self.speaker.spoken[-1], "You are no longer waiting for anyone.")


class CreatedTests(WindowTestCase):
    def test_words(self):
        self.assertEqual(long_ago(12 * 365 * 86400 + 5 * 86400), "12 years")
        self.assertEqual(long_ago(90 * 86400), "3 months")
        self.assertEqual(long_ago(5 * 86400), "5 days")
        stamp = time.mktime((2014, 3, 3, 12, 0, 0, 0, 0, -1))
        self.assertEqual(
            created_text("#py", stamp, now=stamp + 3 * 86400), "#py was made 3 days ago, on 3 March 2014."
        )

    def test_asks_then_says(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/created")
        self.assertEqual(conn.sent[-1], "MODE #test")
        self.assertEqual(self.speaker.spoken[-1], "Asking the server when #test was made.")
        conn.handle_line(f":irc.test 324 {conn.nick} #test +nt")
        conn.handle_line(f":irc.test 329 {conn.nick} #test {int(time.time()) - 5 * 86400}")
        settle()
        self.assertFalse(any("Modes for" in line for line in self.lines()), "the modes are not shown")
        self.assertRegex(self.lines()[-1], r"#test was made 5 days ago, on \d+ \w+ \d{4}\.$")
        conn.sent.clear()
        self.frame.commands.handle("/created")
        self.assertEqual(conn.sent, [], "known now: no need to ask")
        self.assertRegex(self.speaker.spoken[-1], r"^#test was made 5 days ago, on \d+ \w+ \d{4}\.$")


class WhoSaidTests(WindowTestCase):
    def test_who_said(self):
        conn = self.sign_in()
        conn.handle_line(":carol!c@h PRIVMSG #test :I like Pears")
        conn.handle_line(":dave!d@h PRIVMSG #test :pears are better ripe")
        conn.handle_line(":erin!e@h PRIVMSG #test :something else")
        settle()
        self.frame.commands.handle("/whosaid pears")
        self.assertRegex(self.speaker.spoken[-1], r"^dave, \d+ seconds? ago: pears are better ripe$")
        self.frame.commands.handle("/whosaid plums")
        self.assertEqual(self.speaker.spoken[-1], "No one has said plums in #test since the program started.")
        self.frame.commands.handle("/whosaid")
        self.assertEqual(self.speaker.spoken[-1], "Usage: /whosaid and a word, such as /whosaid apple.")
