"""The friends list (release 1.5): network/notify.py, ui/notify_support.py,
F4, /notify and the people menu's "Tell me when they come and go"."""

import time
import unittest
from dataclasses import replace
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network import notify
from simple_irc.network.notify import in_lines, together
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import MAX_NOTIFY, clean_notify_list, with_notify
from test_window import WindowTestCase, settle


def connected(*names, server="test0001"):
    frame = FakeFrame(notify_list=tuple((server, name) for name in names))
    return registered(make_connection(frame))


def said(conn):
    return [message.text for message in conn.frame.messages]


class HelperTests(unittest.TestCase):
    def test_together(self):
        self.assertEqual(together(["bob"]), "bob")
        self.assertEqual(together(["bob", "carol"]), "bob and carol")
        self.assertEqual(together(["bob", "carol", "dave"]), "bob, carol and dave")

    def test_lines_stay_short(self):
        names = [f"person{n:03}" for n in range(200)]
        groups = in_lines(names)
        self.assertGreater(len(groups), 1)
        self.assertEqual([name for group in groups for name in group], names)
        for group in groups:
            self.assertLessEqual(len(" ".join(group)), notify.LINE_ROOM)


class MonitorTests(unittest.TestCase):
    def test_monitor_is_used_and_answers_are_said(self):
        conn = connected("bob", "Carol", "dave")
        conn.handle_line(":srv 005 Apple MONITOR=100 :are supported")
        conn.handle_line(":srv 376 Apple :End of MOTD")
        self.assertEqual(conn.sent, ["MONITOR + bob,Carol,dave"])
        conn.handle_line(":srv 730 Apple :bob!u@h,carol!u@h")
        self.assertEqual(said(conn), ["Friends online now: bob and carol."])
        self.assertEqual(conn.frame.messages[-1].sound, "notify")
        self.assertTrue(conn.frame.messages[-1].speak)
        conn.handle_line(":srv 731 Apple :dave")
        conn.handle_line(":srv 730 Apple :dave!u@h")
        conn.handle_line(":srv 731 Apple :BOB")
        self.assertEqual(said(conn)[1:], ["dave is online.", "bob went offline."])
        self.assertEqual(
            conn.frame.script_events,
            [
                ("NOTIFY", {"server": "Libera", "nick": "bob"}),
                ("NOTIFY", {"server": "Libera", "nick": "carol"}),
                ("NOTIFY", {"server": "Libera", "nick": "dave"}),
                ("UNOTIFY", {"server": "Libera", "nick": "bob"}),
            ],
        )

    def test_nobody_online_at_first_is_quiet(self):
        conn = connected("bob")
        conn.handle_line(":srv 005 Apple MONITOR :are supported")
        conn.handle_line(":srv 422 Apple :No MOTD")
        conn.handle_line(":srv 731 Apple :bob")
        self.assertEqual(said(conn), [])
        conn.handle_line(":srv 730 Apple :bob!u@h")
        self.assertEqual(said(conn), ["bob is online."])

    def test_the_server_limit(self):
        conn = connected("a", "b", "c")
        conn.handle_line(":srv 005 Apple MONITOR=2 :are supported")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.sent, ["MONITOR + a,b"])
        self.assertIn("at most 2", said(conn)[0])
        conn.handle_line(":srv 734 Apple 2 c :Monitor list is full")
        self.assertIn("will not watch any more", said(conn)[-1])

    def test_a_reconnect_sends_the_list_again(self):
        conn = connected("bob")
        conn.handle_line(":srv 005 Apple MONITOR=100 :are supported")
        conn.handle_line(":srv 376 Apple :End")
        conn.handle_line(":srv 730 Apple :bob!u@h")
        conn.notify.stop()
        self.assertEqual(conn.notify.online, {})
        conn.sent.clear()
        conn.frame.messages.clear()
        conn.handle_line(":srv 005 Apple MONITOR=100 :are supported")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.sent, ["MONITOR + bob"])
        conn.handle_line(":srv 730 Apple :bob!u@h")
        self.assertEqual(said(conn), ["Friends online now: bob."])

    def test_strangers_are_ignored(self):
        conn = connected("bob")
        conn.handle_line(":srv 005 Apple MONITOR :are supported")
        conn.handle_line(":srv 376 Apple :End")
        conn.handle_line(":srv 730 Apple :mallory!u@h")
        self.assertEqual(said(conn), [])
        self.assertEqual(conn.frame.script_events, [])

    def test_an_empty_list_sends_nothing(self):
        conn = connected()
        conn.handle_line(":srv 005 Apple MONITOR :are supported")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.sent, [])

    def test_other_servers_lists_are_not_used(self):
        conn = connected("bob", server="elsewhere")
        conn.handle_line(":srv 005 Apple MONITOR :are supported")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.sent, [])


class IsonTests(unittest.TestCase):
    def test_ison_without_monitor(self):
        conn = connected("bob", "Carol")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.sent, ["ISON bob Carol"])
        conn.handle_line(":srv 303 Apple :CAROL")
        self.assertEqual(said(conn), ["Friends online now: CAROL."])
        conn.sent.clear()
        conn.notify.tick()
        self.assertEqual(conn.sent, [], "not a minute yet")
        with mock.patch("time.time", return_value=time.time() + notify.ISON_EVERY + 1):
            conn.notify.tick()
        self.assertEqual(conn.sent, ["ISON bob Carol"])
        conn.handle_line(":srv 303 Apple :bob")
        self.assertEqual(said(conn)[1:], ["bob is online.", "CAROL went offline."])

    def test_an_unanswered_question_is_not_asked_again(self):
        conn = connected("bob")
        conn.handle_line(":srv 376 Apple :End")
        conn.sent.clear()
        with mock.patch("time.time", return_value=time.time() + notify.ISON_EVERY + 1):
            conn.notify.tick()
        self.assertEqual(conn.sent, [])

    def test_not_asked_while_disconnected(self):
        conn = connected("bob")
        with mock.patch("time.time", return_value=time.time() + notify.ISON_EVERY + 1):
            conn.notify.tick()
        self.assertEqual(conn.sent, [])

    def test_a_long_list_uses_several_lines(self):
        names = [f"person{n:03}" for n in range(MAX_NOTIFY)]
        conn = connected(*names)
        conn.handle_line(":srv 376 Apple :End")
        self.assertGreater(len(conn.sent), 1)
        self.assertTrue(all(line.startswith("ISON ") for line in conn.sent))
        for _ in conn.sent:
            conn.handle_line(":srv 303 Apple :")
        self.assertEqual(len(conn.notify.asked), 0)


class SummaryTests(unittest.TestCase):
    def test_what_f4_says(self):
        conn = connected()
        self.assertIn("empty", conn.notify.summary())
        conn = connected("bob", "carol")
        self.assertIn("Not connected", conn.notify.summary())
        conn.handle_line(":srv 005 Apple MONITOR :are supported")
        conn.handle_line(":srv 376 Apple :End")
        self.assertEqual(conn.notify.summary(), "Nobody on your friends list is online.")
        conn.handle_line(":srv 730 Apple :bob!u@h")
        self.assertEqual(conn.notify.summary(), "Online: bob. Not online: carol.")


class SettingsTests(unittest.TestCase):
    def test_cleaning(self):
        raw = [
            ["s1", "bob"],
            ["s1", "BOB"],
            ["s1", "bad nick"],
            ["", "carol"],
            ["s2", "bob"],
            "nonsense",
            ["s1"],
            [1, 2],
        ]
        self.assertEqual(clean_notify_list(raw), (("s1", "bob"), ("s2", "bob")))
        self.assertEqual(clean_notify_list("x"), ())
        many = [["s1", f"p{n}"] for n in range(MAX_NOTIFY + 5)]
        self.assertEqual(len(clean_notify_list(many)), MAX_NOTIFY)

    def test_adding_and_removing(self):
        current = (("s1", "bob"), ("s2", "bob"))
        self.assertEqual(with_notify(current, "s1", "Carol", True), (*current, ("s1", "Carol")))
        self.assertEqual(with_notify(current, "s1", "BOB", False), (("s2", "bob"),))


class CommandTests(WindowTestCase):
    def last(self):
        return self.lines()[-1].split(" ", 1)[-1]

    def test_add_list_and_remove(self):
        conn = self.sign_in()
        conn.handle_line(":srv 005 Apple MONITOR=100 :are supported")
        conn.handle_line(":srv 376 Apple :End")
        conn.sent.clear()
        self.frame.commands.handle("/notify add bob")
        settle()
        self.assertEqual(conn.sent, ["MONITOR + bob"])
        self.assertEqual(self.frame.settings.notify_list, (("loc1", "bob"),))
        self.assertEqual(self.saved[-1].notify_list, (("loc1", "bob"),))
        self.assertIn("You will hear when bob", self.last())
        self.frame.commands.handle("/notify add BOB")
        settle()
        self.assertIn("already on your friends list", self.last())
        self.frame.commands.handle("/notify list")
        settle()
        self.assertIn(": bob.", self.last())
        conn.handle_line(":srv 730 Apple :bob!u@h")
        self.frame.commands.handle("/notify")
        settle()
        self.assertEqual(self.last(), "Online: bob.")
        conn.sent.clear()
        self.frame.commands.handle("/notify remove Bob")
        settle()
        self.assertEqual(conn.sent, ["MONITOR - bob"])
        self.assertEqual(self.frame.settings.notify_list, ())
        self.assertIn("bob is off your friends list", self.last())
        self.frame.commands.handle("/notify remove bob")
        settle()
        self.assertIn("not on your friends list", self.last())

    def test_bad_names_and_usage(self):
        self.sign_in()
        self.frame.commands.handle("/notify add #chan")
        settle()
        self.assertEqual(self.frame.settings.notify_list, ())
        self.frame.commands.handle("/notify fly")
        settle()
        self.assertTrue(self.last().startswith("Usage: /notify"))

    def test_the_list_is_full(self):
        names = tuple(("loc1", f"p{n}") for n in range(MAX_NOTIFY))
        self.frame.settings = replace(self.frame.settings, notify_list=names)
        self.frame.commands.handle("/notify add bob")
        settle()
        self.assertIn("is full", self.last())

    def test_the_people_menu(self):
        self.assertIn(("Tell me when they come and &go", "/notify add {nick}"), self.frame.people.actions)

    def test_the_key(self):
        self.assertIn(("F4", "/notify", ""), DEFAULT_KEYS)


if __name__ == "__main__":
    unittest.main()
