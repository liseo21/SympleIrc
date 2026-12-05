"""Release 1.0 security review: what a server sends cannot make the IRCv3 notes
(versions 42 to 44) grow without end."""

import unittest
from unittest import mock

import support  # noqa: F401  (finds the program)

from simple_irc.network import channel_members
from simple_irc.network.channel_members import ChannelMembers
from simple_irc.protocol import irc_protocol
from simple_irc.protocol.irc_protocol import remember
from test_ircv3 import connected

T1 = "2026-12-05T10:00:00.000Z"


class RememberTests(unittest.TestCase):
    def test_oldest_is_forgotten_past_the_limit(self):
        notes: dict = {}
        for n in range(5):
            remember(notes, f"k{n}", n, limit=3)
        self.assertEqual(notes, {"k2": 2, "k3": 3, "k4": 4})

    def test_a_changed_note_counts_as_new(self):
        notes = {"a": 1, "b": 2, "c": 3}
        remember(notes, "a", 9, limit=3)
        remember(notes, "d", 4, limit=3)
        self.assertEqual(list(notes), ["c", "a", "d"])


class ConnectionLimitTests(unittest.TestCase):
    def test_message_times_for_endless_places(self):
        conn = connected()
        for n in range(irc_protocol.MAX_REMEMBERED + 50):
            conn.handle_line(f"@time={T1} :bot{n}!u@h PRIVMSG Apple :hi")
        self.assertEqual(len(conn.latest), irc_protocol.MAX_REMEMBERED)
        self.assertIn("bot1049", conn.latest)

    def test_typing_from_endless_people(self):
        conn = connected(hear_typing=True)
        for n in range(irc_protocol.MAX_REMEMBERED + 10):
            conn.handle_line(f"@+typing=active :bot{n}!u@h TAGMSG Apple")
        self.assertEqual(len(conn.events.typing), irc_protocol.MAX_REMEMBERED)


class AwayLimitTests(unittest.TestCase):
    def test_quitting_forgets_away(self):
        members = ChannelMembers()
        members.set_away("bob", True)
        members.quit("Bob")
        self.assertFalse(members.is_away("bob"))

    def test_away_list_stops_growing(self):
        members = ChannelMembers()
        with mock.patch.object(channel_members, "MAX_AWAY", 3):
            for name in ("a", "b", "c", "d"):
                members.set_away(name, True)
            self.assertEqual(members.away, {"a", "b", "c"})
            members.set_away("a", False)
            members.set_away("d", True)
        self.assertEqual(members.away, {"b", "c", "d"})


if __name__ == "__main__":
    unittest.main()
