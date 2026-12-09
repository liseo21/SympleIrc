"""Releases 3.46 and 3.47: when someone was last around (/seen), and how busy a
channel has been (/stats), in seen_stats.py."""

import unittest

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from test_window import WindowTestCase, settle


class SeenRecordTests(unittest.TestCase):
    def test_what_is_kept(self):
        conn = make_connection(FakeFrame())
        registered(conn, ("#test",))
        conn.handle_line(":bob!u@h JOIN #test")
        self.assertEqual(conn.seen["bob"][2], "joined #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        self.assertEqual(conn.seen["bob"][2], "spoke in #test")
        conn.handle_line(":bob!u@h NICK :bobby")
        self.assertEqual(conn.seen["bob"][2], "changed nickname to bobby")
        self.assertEqual(conn.seen["bobby"][2], "changed nickname from bob")
        conn.handle_line(":bobby!u@h PART #test")
        self.assertEqual(conn.seen["bobby"][2], "left #test")
        conn.handle_line(":carol!u@h QUIT :bye")
        self.assertEqual(conn.seen["carol"][2], "quit")
        self.assertNotIn(conn.nick.lower(), conn.seen)

    def test_counted(self):
        conn = make_connection(FakeFrame())
        registered(conn, ("#test",))
        for nick in ("bob", "bob", "carol"):
            conn.handle_line(f":{nick}!u@h PRIVMSG #test :hi")
        conn.handle_line(f":dave!u@h PRIVMSG {conn.nick} :private")
        self.assertEqual(dict(conn.stats["#test"]), {"bob": 2, "carol": 1})


class SeenWindowTests(WindowTestCase):
    def test_seen(self):
        self.frame.commands.handle("/seen zed")
        self.assertEqual(self.speaker.spoken[-1], "You have not seen zed since the program started.")
        conn = self.sign_in()
        self.frame.commands.handle("/seen carol")
        self.assertEqual(self.speaker.spoken[-1], "carol is in #test now.")
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        settle()
        self.frame.commands.handle("/seen @bob")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("bob spoke in #test "), said)
        self.assertTrue(said.endswith("ago, and is in #test now."), said)
        conn.handle_line(":bob!u@h QUIT :bye")
        settle()
        self.frame.commands.handle("/seen bob")
        self.assertTrue(self.speaker.spoken[-1].startswith("bob quit "))
        self.assertTrue(self.speaker.spoken[-1].endswith(" ago."))
        self.frame.commands.handle("/seen")
        self.assertIn("Usage: /seen", self.speaker.spoken[-1])


class StatsWindowTests(WindowTestCase):
    def test_stats(self):
        self.frame.commands.handle("/stats")
        self.assertIn("Go to a channel first", self.speaker.spoken[-1])
        conn = self.sign_in()
        for nick in ("carol", "carol", "dave", "carol", "eve"):
            conn.handle_line(f":{nick}!u@h PRIVMSG #test :hi")
        settle()
        self.frame.commands.handle("/stats")
        said = self.speaker.spoken[-1]
        self.assertTrue(said.startswith("#test: 6 messages since "), said)
        self.assertTrue(said.endswith("from 4 people. Most: carol 3, bob 1, dave 1."), said)


if __name__ == "__main__":
    unittest.main()
