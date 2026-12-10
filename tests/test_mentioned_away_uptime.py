"""Releases 3.72 to 3.74: answering whoever mentioned you (/mentioned), who is
away (/awaylist) and how long things have run (/uptime)."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from test_window import WindowTestCase, settle


class MentionedTests(WindowTestCase):
    def test_mentioned(self):
        self.frame.commands.handle("/mentioned")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/mentioned")
        self.assertEqual(self.speaker.spoken[-1], "Answering bob.", "bob said apple while signing in")
        conn.handle_line(":carol!u@h PRIVMSG #test :Apple, lunch?")
        conn.handle_line(":dave!u@h PRIVMSG #test :not about you")
        settle()
        self.frame.commands.handle("/mentioned")
        self.assertEqual(self.frame.input_box.GetValue(), "carol: ")
        self.assertEqual(self.speaker.spoken[-1], "Answering carol.")

    def test_key(self):
        self.assertIn(("Alt+Shift+M", "/mentioned", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+M"))


class AwayListTests(WindowTestCase):
    def test_away(self):
        conn = self.sign_in()
        self.frame.commands.handle("/awaylist")
        self.assertEqual(
            self.speaker.spoken[-1], "No one in #test is marked away, as far as the server has said."
        )
        conn.handle_line(":bob!u@h AWAY :lunch")
        conn.handle_line(":carol!u@h AWAY :gone")
        settle()
        self.frame.commands.handle("/awaylist")
        self.assertEqual(self.speaker.spoken[-1], "2 people in #test are away: bob, carol.")
        conn.handle_line(":carol!u@h AWAY")
        settle()
        self.frame.commands.handle("/awaylist")
        self.assertEqual(self.speaker.spoken[-1], "1 person in #test is away: bob.")


class UptimeTests(WindowTestCase):
    def test_uptime(self):
        self.frame.commands.handle("/uptime")
        self.assertEqual(
            self.speaker.spoken[-1],
            "The program has been open 1 second. 0 channel messages and 0 private messages since it opened.",
        )
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG Apple :psst")
        settle()
        self.frame.commands.handle("/uptime")
        said = self.speaker.spoken[-1]
        self.assertIn("Local connected ", said)
        self.assertTrue(said.endswith("2 channel messages and 1 private messages since it opened."), said)


class ClosingTests(WindowTestCase):
    def test_a_line_after_closing(self):
        """A server line can still be waiting to be shown when the window closes."""
        frame = self.frame
        frame.Close()
        settle()
        self.closed = True
        frame.waiting_lines += 1
        frame.show_waiting("late line", True, True, False, None, False, None, None, None, False, None)
        frame.replace_now("loc1", "id", "gone")
        self.assertEqual(frame.waiting_lines, 0)
