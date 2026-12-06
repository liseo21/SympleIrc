"""Busy channels made calm (release 2.6): network/channel_noise.py, Control+E
and /channelnoise."""

import unittest

import support  # noqa: F401  (finds the program)
from support import FakeFrame, make_connection, registered

from simple_irc.network.channel_noise import RECENT_SECONDS, is_netsplit
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import NOISE_MODES, clean_place_speech
from test_window import WindowTestCase, settle

SPLIT = "irc.one.net irc.two.net"


def conn_with(mode="all", channels=("#test",)):
    noise = () if mode == "all" else (("test0001", "#test", mode),)
    conn = registered(make_connection(FakeFrame(channel_noise=noise)), channels)
    conn.now = 1000.0  # pyright: ignore[reportAttributeAccessIssue]
    conn.noise.clock = lambda: conn.now  # pyright: ignore[reportAttributeAccessIssue]
    return conn


def shown(conn):
    return [m.text for m in conn.frame.messages if not m.hidden]


def hidden(conn):
    return [m.text for m in conn.frame.messages if m.hidden]


class NetsplitWordsTests(unittest.TestCase):
    def test_what_counts(self):
        self.assertTrue(is_netsplit("irc.one.net irc.two.net"))
        self.assertTrue(is_netsplit("*.net *.split"))
        for reason in (
            "",
            "Quit: bye",
            "irc.one.net",
            "irc.one.net irc.one.net",
            "going to bed now",
            "a.b c d",
        ):
            self.assertFalse(is_netsplit(reason), reason)

    def test_loading_the_choices(self):
        raw = [["s1", "#A", "recent"], ["s1", "#b", "none"], ["s1", "#c", "all"], ["s1", "#d", "mentions"]]
        self.assertEqual(clean_place_speech(raw, NOISE_MODES), (("s1", "#a", "recent"), ("s1", "#b", "none")))


class ShowAllTests(unittest.TestCase):
    def test_as_before(self):
        conn = conn_with("all")
        for line in (
            ":bob!u@h JOIN #test",
            ":bob!u@h NICK robert",
            ":robert!u@h PART #test",
            ":carol!u@h JOIN #test",
        ):
            conn.handle_line(line)
        conn.handle_line(f":carol!u@h QUIT :{SPLIT}")
        self.assertEqual(hidden(conn), [])
        self.assertIn("carol quit.", shown(conn), "no netsplit grouping on show all")


class NoneTests(unittest.TestCase):
    def test_everything_hidden(self):
        conn = conn_with("none")
        conn.handle_line(":bob!u@h JOIN #test")
        conn.handle_line(":bob!u@h NICK robert")
        conn.handle_line(":robert!u@h PART #test")
        conn.handle_line(":carol!u@h JOIN #test")
        conn.handle_line(":carol!u@h QUIT :bye")
        self.assertEqual(shown(conn), [])
        self.assertEqual(len(hidden(conn)), 5)

    def test_chat_still_shows(self):
        conn = conn_with("none")
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        self.assertEqual(shown(conn), ["bob: hello"])

    def test_someone_also_in_a_show_all_channel(self):
        conn = conn_with("none", ("#test", "#other"))
        conn.handle_line(":bob!u@h JOIN #test")
        conn.handle_line(":bob!u@h JOIN #other")
        conn.handle_line(":bob!u@h QUIT :bye")
        self.assertIn("bob quit.", shown(conn))


class RecentTests(unittest.TestCase):
    def test_only_people_who_talked(self):
        conn = conn_with("recent")
        conn.handle_line(":bob!u@h JOIN #test")
        conn.handle_line(":carol!u@h JOIN #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :hi all")
        conn.handle_line(":bob!u@h PART #test")
        conn.handle_line(":carol!u@h PART #test")
        self.assertIn("bob left #test.", shown(conn))
        self.assertNotIn("carol left #test.", shown(conn))
        self.assertIn("carol left #test.", hidden(conn))

    def test_ten_minutes_later(self):
        conn = conn_with("recent")
        conn.handle_line(":bob!u@h JOIN #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        conn.now += RECENT_SECONDS + 1  # pyright: ignore[reportAttributeAccessIssue]
        conn.handle_line(":bob!u@h PART #test")
        self.assertIn("bob left #test.", hidden(conn))

    def test_a_new_nickname_keeps_their_talking(self):
        conn = conn_with("recent")
        conn.handle_line(":bob!u@h JOIN #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :hi")
        conn.handle_line(":bob!u@h NICK robert")
        conn.handle_line(":robert!u@h PART #test")
        self.assertIn("bob is now known as robert.", shown(conn))
        self.assertIn("robert left #test.", shown(conn))


class NetsplitTests(unittest.TestCase):
    def test_one_line_each_way(self):
        conn = conn_with("none")
        for nick in ("a1", "a2", "a3"):
            conn.handle_line(f":{nick}!u@h JOIN #test")
        for nick in ("a1", "a2", "a3"):
            conn.handle_line(f":{nick}!u@h QUIT :{SPLIT}")
        conn.noise.flush()
        self.assertEqual(shown(conn), ["Netsplit: 3 people left, as irc.one.net and irc.two.net lost touch."])
        conn.frame.messages.clear()
        for nick in ("a1", "a2", "a3"):
            conn.handle_line(f":{nick}!u@h JOIN #test")
        conn.noise.flush()
        self.assertEqual(shown(conn), ["Netsplit over: 3 people came back."])

    def test_recent_too(self):
        conn = conn_with("recent")
        conn.handle_line(":a1!u@h JOIN #test")
        conn.handle_line(":a1!u@h PRIVMSG #test :hi")
        conn.handle_line(f":a1!u@h QUIT :{SPLIT}")
        conn.noise.flush()
        self.assertEqual(
            shown(conn)[-1], "Netsplit: 1 person left, as irc.one.net and irc.two.net lost touch."
        )


class CommandTests(WindowTestCase):
    def test_going_through_the_choices(self):
        conn = self.sign_in()
        self.frame.commands.handle("/channelnoise")
        settle()
        self.assertIn(
            "#test shows everyone joining, leaving and changing nickname. Control E changes it.",
            self.speaker.spoken,
        )
        expected = [(("loc1", "#test", "recent"),), (("loc1", "#test", "none"),), ()]
        for want in expected:
            self.frame.shortcuts.run("/channelnoise next")
            self.assertEqual(self.saved[-1].channel_noise, want)
        self.assertEqual(conn.noise.mode("#test"), "all")

    def test_hidden_lines_stay_in_the_review_buffer(self):
        conn = self.sign_in()
        self.frame.commands.handle("/channelnoise none")
        conn.handle_line(":dave!u@h JOIN #test")
        settle()
        self.assertNotIn("dave joined #test.", " ".join(self.lines()))
        self.assertIn("Local, dave joined #test.", self.frame.review.all_lines)
        self.assertNotIn("dave joined #test.", self.speaker.spoken)

    def test_not_in_a_channel(self):
        self.frame.commands.handle("/channelnoise none")
        settle()
        self.assertTrue(self.speaker.spoken)

    def test_the_key(self):
        self.assertIn(("Ctrl+E", "/channelnoise next", ""), DEFAULT_KEYS)

    def test_a_bad_choice(self):
        self.sign_in()
        self.frame.commands.handle("/channelnoise loud")
        settle()
        self.assertIn("Usage: /channelnoise all", " ".join(self.speaker.spoken))


if __name__ == "__main__":
    unittest.main()
