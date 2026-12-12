"""Release 9.0: the made-up channels some servers list to a new connection, to confuse spam
bots, are left out of the channel list, and you are told to refresh later."""

import unittest

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered


def connected():
    return registered(make_connection(FakeFrame()))


def send_list(conn, *channels):
    conn.handle_line(":srv 321 Apple Channel :Users  Name")
    for name, users, topic in channels:
        conn.handle_line(f":srv 322 Apple {name} {users} :{topic}")
    conn.handle_line(":srv 323 Apple :End of /LIST")


class FakeChannelTests(unittest.TestCase):
    def test_only_fakes(self):
        conn = connected()
        conn.channel_list.request()
        send_list(
            conn,
            ("#spamT", 7, "Fake channel for confusing spambots"),
            ("#spamFpir", 19, "Fake channel for confusing spambots"),
        )
        listing = conn.channel_list
        self.assertEqual(listing.channels, [])
        self.assertEqual(listing.fakes, 2)
        self.assertIn("2 fake channels left out", listing.fake_note())
        self.assertIn("Refresh from the server", listing.fake_note())
        self.assertFalse(listing.fresh_enough())  # the next /list asks again

    def test_real_ones_kept(self):
        conn = connected()
        conn.channel_list.request()
        send_list(conn, ("#python", 1200, "The Python language"), ("#spamX", 3, "Fake channel"))
        listing = conn.channel_list
        self.assertEqual([c.name for c in listing.channels], ["#python"])
        self.assertIn("1 fake channel left out", listing.fake_note())
        self.assertTrue(listing.fresh_enough())

    def test_no_fakes_no_note(self):
        conn = connected()
        conn.channel_list.request()
        send_list(conn, ("#fakery", 4, "We talk about fakes and channels"))
        self.assertEqual(len(conn.channel_list.channels), 1)
        self.assertEqual(conn.channel_list.fake_note(), "")
