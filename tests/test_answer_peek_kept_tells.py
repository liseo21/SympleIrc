"""Releases 3.31 to 3.33: answering your last private message (answer.py), hearing
another channel (peek.py), and /tell kept when the program closes (tells.py)."""

import json
import unittest
from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.network import tells
from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from test_window import WindowTestCase, settle


class KeyTests(unittest.TestCase):
    def test_keys(self):
        for key, command in (("Ctrl+Shift+F9", "/answer ..."), ("Ctrl+Shift+F12", "/peek ...")):
            self.assertIn((key, command, ""), DEFAULT_KEYS)
            self.assertIsNone(refused(key))


# ---- 3.31: /answer ---------------------------------------------------------------------------


class AnswerTests(WindowTestCase):
    def test_answering_from_anywhere(self):
        self.frame.commands.handle("/answer hi")
        self.assertIn("No one has sent you a private message", self.speaker.spoken[-1])
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG Apple :are you there?")
        conn.handle_line(":carol!u@h PRIVMSG Apple :hello")
        conn.handle_line(":carol!u@h NICK :carol_away")
        settle()
        conn.switch_to("#test")
        self.frame.commands.handle("/answer")
        self.assertEqual(
            self.speaker.spoken[-1],
            f"Your last private message was from carol_away, on {conn.name}. "
            "/answer and words sends to them.",
        )
        conn.sent.clear()
        self.frame.commands.handle("/answer back soon")
        settle()
        self.assertEqual(conn.sent, ["PRIVMSG carol_away :back soon"])
        self.assertEqual(self.speaker.spoken[-1], "Sent to carol_away.")
        self.assertEqual(conn.channel, "#test", "you stay where you are")

    def test_channel_messages_do_not_count(self):
        conn = self.sign_in()
        conn.handle_line(":bob!u@h PRIVMSG #test :hi all")
        self.assertIsNone(conn.last_private)


# ---- 3.32: /peek -----------------------------------------------------------------------------


class PeekTests(WindowTestCase):
    def test_hearing_another_channel(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        for n in range(1, 6):
            conn.handle_line(f":bob!u@h PRIVMSG #other :line {n}")
        conn.handle_line(":carol!u@h JOIN #other")
        settle()
        conn.switch_to("#test")
        self.frame.commands.handle("/peek other")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("Last 3 in #other: "), said)
        self.assertIn("line 3", said)
        self.assertIn("line 5", said)
        self.assertNotIn("line 2", said)
        self.assertNotIn("joined", said, "only messages count")
        self.frame.commands.handle("/peek #other 50")
        self.assertTrue(self.speaker.spoken[-1].startswith("Last 6 in #other"), "with the one before joining")
        self.assertEqual(conn.channel, "#test")

    def test_mistakes(self):
        self.sign_in()
        self.frame.commands.handle("/peek")
        self.assertIn("Usage: /peek", self.speaker.spoken[-1])
        self.frame.commands.handle("/peek #nowhere")
        self.assertIn("You are not in #nowhere", self.speaker.spoken[-1])
        self.frame.commands.handle("/peek #test x")
        self.assertIn("Usage: /peek", self.speaker.spoken[-1])


# ---- 3.33: /tell kept -----------------------------------------------------------------------


class KeptTellTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: tells.path().unlink(missing_ok=True))

    def test_kept_only_if_chosen(self):
        conn = make_connection(FakeFrame())
        registered(conn)
        conn.tells.add("bob", "hello")
        self.assertFalse(tells.path().exists())

    def test_kept_and_brought_back(self):
        frame = FakeFrame(keep_reminders=True)
        conn = make_connection(frame, id="s1")
        registered(conn)
        conn.tells.add("bob", "hello")
        conn.tells.add("carol", "hi")
        self.assertEqual(
            json.loads(tells.path().read_text(encoding="utf-8")),
            [
                {"server": "s1", "nick": "bob", "text": "hello"},
                {"server": "s1", "nick": "carol", "text": "hi"},
            ],
        )
        conn.handle_line(":bob!u@h JOIN #test")
        self.assertEqual(len(json.loads(tells.path().read_text(encoding="utf-8"))), 1, "sent, so not kept")
        later = make_connection(FakeFrame(keep_reminders=True), id="s1")
        other = make_connection(later.frame, id="s2")
        self.assertEqual(tells.load_all([later, other]), 1)
        self.assertEqual(later.tells.waiting, [("carol", "hi")])
        self.assertEqual(other.tells.waiting, [])

    def test_switching_off_forgets(self):
        frame = FakeFrame(keep_reminders=True)
        conn = make_connection(frame)
        conn.tells.add("bob", "hello")
        frame.settings = replace(frame.settings, keep_reminders=False)
        tells.save_all(frame)
        self.assertFalse(tells.path().exists())

    def test_damaged_file(self):
        tells.path().parent.mkdir(parents=True, exist_ok=True)
        tells.path().write_text(
            '[{"server": "s1", "nick": "a b", "text": "x"}, 5, {"server": "s1"}]', encoding="utf-8"
        )
        conn = make_connection(FakeFrame(), id="s1")
        self.assertEqual(tells.load_all([conn]), 0)
        tells.path().write_text("not json", encoding="utf-8")
        self.assertEqual(tells.load_all([conn]), 0)


if __name__ == "__main__":
    unittest.main()
