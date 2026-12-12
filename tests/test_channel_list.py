"""The channel list (release 1.4): network/channel_list.py, the window in
ui/channel_list_dialog.py, F11 and /list."""

import time
import unittest
from unittest import mock

import wx

from support import FakeFrame, make_connection, registered

from simple_irc.network import channel_list
from simple_irc.network.channel_list import ChannelList, ListedChannel, search
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.channel_list_dialog import MOST_SHOWN, ChannelListDialog
from test_window import WindowTestCase, check_labels, settle


def connected():
    return registered(make_connection(FakeFrame()))


def send_list(conn, *channels):
    conn.handle_line(":srv 321 Apple Channel :Users  Name")
    for name, users, topic in channels:
        conn.handle_line(f":srv 322 Apple {name} {users} :{topic}")
    conn.handle_line(":srv 323 Apple :End of /LIST")


class CollectingTests(unittest.TestCase):
    def test_the_list_arrives(self):
        conn = connected()
        self.assertTrue(conn.channel_list.request())
        self.assertEqual(conn.sent, ["LIST"])
        self.assertTrue(conn.channel_list.fetching)
        send_list(
            conn,
            ("#python", "1204", "[+nt] The \x02Python\x02 language"),
            ("#quiet", "1", ""),
            ("*", "3", "a secret channel the server hides"),
        )
        listing = conn.channel_list
        self.assertFalse(listing.fetching)
        self.assertTrue(listing.complete)
        self.assertEqual(
            listing.channels,
            [ListedChannel("#python", 1204, "The Python language"), ListedChannel("#quiet", 1, "")],
        )
        self.assertEqual(conn.frame.messages, [], "the list is not printed line by line")

    def test_a_recent_list_is_used_again(self):
        conn = connected()
        conn.channel_list.request()
        send_list(conn, ("#a", "5", "x"))
        conn.sent.clear()
        self.assertFalse(conn.channel_list.request(), "still fresh")
        self.assertTrue(conn.channel_list.request(fresh=True))
        self.assertEqual(conn.sent, ["LIST"])
        send_list(conn, ("#a", "5", "x"))
        with mock.patch("time.time", return_value=time.time() + channel_list.REUSE_FOR + 1):
            self.assertTrue(conn.channel_list.request(), "too old, so asked again")

    def test_asking_twice_while_it_arrives(self):
        conn = connected()
        conn.channel_list.request()
        self.assertFalse(conn.channel_list.request(fresh=True))
        with mock.patch("time.time", return_value=time.time() + channel_list.GIVE_UP + 1):
            self.assertTrue(conn.channel_list.request(), "the server never answered, so ask again")

    def test_limits(self):
        conn = connected()
        with mock.patch.object(channel_list, "MAX_CHANNELS", 2):
            send_list(conn, ("#a", "1", ""), ("#b", "x", "t" * 1000), ("#c", "3", ""))
        listing = conn.channel_list
        self.assertEqual([c.name for c in listing.channels], ["#a", "#b"])
        self.assertTrue(listing.cut_short)
        self.assertEqual(listing.channels[1].users, 0, "a count that makes no sense")
        self.assertEqual(len(listing.channels[1].topic), channel_list.MAX_TOPIC)

    def test_the_server_refuses(self):
        conn = connected()
        conn.channel_list.request()
        conn.handle_line(":srv 263 Apple LIST :Server load is temporarily too heavy")
        self.assertFalse(conn.channel_list.fetching)
        self.assertEqual(
            conn.frame.last().text,
            "The server would not send its channel list now: Server load is temporarily too heavy",
        )
        self.assertTrue(conn.channel_list.request(), "asks again next time")

    def test_a_dropped_connection_stops_it(self):
        conn = connected()
        conn.channel_list.request()
        conn.handle_line(":srv 322 Apple #a 4 :x")
        conn.channel_list.stopped()
        self.assertFalse(conn.channel_list.fetching)
        self.assertEqual(len(conn.channel_list.channels), 1, "what arrived is kept to look through")
        self.assertTrue(conn.channel_list.request())


class SearchTests(unittest.TestCase):
    channels = [
        ListedChannel("#python", 1204, "The Python language"),
        ListedChannel("#rust", 900, "A language empowering everyone"),
        ListedChannel("#Pythonistas", 5, "Snakes and code"),
    ]

    def test_busiest_first(self):
        self.assertEqual([c.name for c in search(self.channels, "")], ["#python", "#rust", "#Pythonistas"])

    def test_name_and_topic_every_word(self):
        self.assertEqual([c.name for c in search(self.channels, "PYTHON")], ["#python", "#Pythonistas"])
        self.assertEqual([c.name for c in search(self.channels, "language")], ["#python", "#rust"])
        self.assertEqual([c.name for c in search(self.channels, "python language")], ["#python"])
        self.assertEqual(search(self.channels, "cobol"), [])

    def test_how_one_reads(self):
        self.assertEqual(self.channels[0].describe(), "#python, 1,204 people: The Python language")
        self.assertEqual(ListedChannel("#x", 1, "").describe(), "#x, 1 person")


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.app = wx.App.Get() or wx.App()
        self.listing = ChannelList(mock.Mock())
        self.listing.on_start()
        for name, users, topic in (("#python", "1204", "The Python language"), ("#rust", "900", "Rust")):
            self.listing.on_item(["Apple", name, users, topic])
        self.listing.on_end()
        self.said = []
        self.dialog = ChannelListDialog(None, self.listing, "Libera", "", self.said.append)
        self.addCleanup(self.dialog.Destroy)

    def shown(self):
        box = self.dialog.channel_list
        return [box.GetString(i) for i in range(box.GetCount())]

    def test_it_reads_well(self):
        check_labels(self, self.dialog)
        self.assertEqual(
            self.shown(), ["#python, 1,204 people: The Python language", "#rust, 900 people: Rust"]
        )
        self.assertEqual(self.dialog.list_label.GetLabel(), "&Channels: 2 on the server")

    def test_searching(self):
        self.dialog.search_box.ChangeValue("rust")
        self.dialog.show_found()
        self.assertEqual(self.shown(), ["#rust, 900 people: Rust"])
        self.assertEqual(self.dialog.list_label.GetLabel(), "&Channels: 2 on the server, 1 match")

    def test_joining(self):
        self.dialog.channel_list.SetSelection(1)
        with mock.patch.object(self.dialog, "EndModal") as end:
            self.dialog.join()
        end.assert_called_once_with(wx.ID_OK)
        self.assertEqual(self.dialog.chosen, "#rust")

    def test_while_it_arrives(self):
        self.listing.on_start()
        self.dialog.was_fetching = True
        self.listing.on_item(["Apple", "#a", "3", ""])
        self.dialog.check()
        self.assertEqual(
            self.dialog.list_label.GetLabel(), "&Channels: getting the list from the server, 1 so far"
        )
        self.assertEqual(self.shown(), ["#a, 3 people"])
        self.listing.on_end()
        self.dialog.check()
        self.assertEqual(self.said, ["Channel list: 1 channels on Libera."])

    def test_a_huge_list_shows_the_busiest(self):
        self.listing.on_start()
        for n in range(MOST_SHOWN + 10):
            self.listing.on_item(["Apple", f"#c{n}", str(n), ""])
        self.listing.on_end()
        self.dialog.show_found()
        self.assertEqual(self.dialog.channel_list.GetCount(), MOST_SHOWN)
        self.assertEqual(self.shown()[0], f"#c{MOST_SHOWN + 9}, {MOST_SHOWN + 9:,} people")
        self.assertIn("the busiest 1,000 shown: search to narrow it", self.dialog.list_label.GetLabel())

    def test_already_searched(self):
        dialog = ChannelListDialog(None, self.listing, "Libera", "python", self.said.append)
        self.addCleanup(dialog.Destroy)
        self.assertEqual(dialog.channel_list.GetCount(), 1)


class CommandTests(WindowTestCase):
    def show_modal(self, dialog):
        if isinstance(dialog, ChannelListDialog):
            self.shown.append("ChannelListDialog")
            dialog.chosen = "#python"
            return wx.ID_OK
        return super().show_modal(dialog)

    def test_list_asks_and_joins(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/list python")
        settle()
        self.assertEqual(self.shown, ["ChannelListDialog"])
        self.assertEqual(conn.sent, ["LIST", "JOIN #python"])

    def test_not_connected(self):
        self.frame.commands.handle("/list")
        settle()
        self.assertEqual(
            self.lines()[-1].split(" ", 1)[-1], "Not connected, so there is no channel list to get."
        )
        self.assertEqual(self.shown, [])

    def test_the_key(self):
        self.assertIn(("F11", "/list", ""), DEFAULT_KEYS)

    def test_escape_stops_the_timers_first(self):
        # Release 9.4: a search timer going off after Escape closed the window crashed
        # the whole program.
        running = []

        def escape(dialog):
            if isinstance(dialog, ChannelListDialog):
                dialog.search_box.SetValue("py")  # starts the search timer
                self.assertTrue(dialog.search_timer.IsRunning())
                real_destroy = dialog.Destroy

                def destroy():
                    running.append(dialog.search_timer.IsRunning() or dialog.check_timer.IsRunning())
                    return real_destroy()

                dialog.Destroy = destroy
                return wx.ID_CANCEL
            return super(CommandTests, self).show_modal(dialog)

        self.sign_in()
        with mock.patch.object(self, "show_modal", side_effect=escape):
            self.frame.commands.handle("/list")
        settle()
        self.assertEqual(running, [False])


class ClosingTests(WindowTests):
    def test_nothing_runs_once_closing(self):
        self.dialog.search_box.SetValue("rust")
        self.dialog.stop_timers()
        self.assertFalse(self.dialog.search_timer.IsRunning())
        self.assertFalse(self.dialog.check_timer.IsRunning())
        ran = []
        self.dialog.when_alive(lambda: ran.append(1))
        self.dialog.on_text(mock.Mock())
        self.assertEqual(ran, [])
        self.assertFalse(self.dialog.search_timer.IsRunning())


if __name__ == "__main__":
    unittest.main()
