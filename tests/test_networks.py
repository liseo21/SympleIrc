"""Choosing a network and registering your nickname (release 2.2):
settings/networks.py, the Servers tab's "Add from the list of networks",
first_run.with_network, and /register."""

import unittest
from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)

from simple_irc.settings.networks import NETWORKS
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, ServerProfile, validate_profile
from simple_irc.ui import first_run, settings_dialog
from simple_irc.ui.register_dialog import RegisterDialog, register_problem
from simple_irc.ui.server_dialog import ServerDialog
from simple_irc.ui.settings_dialog import SettingsDialog
from test_window import WindowTestCase, check_labels, settle


class ListTests(unittest.TestCase):
    def test_each_network_makes_a_good_server(self):
        names = [network.name for network in NETWORKS]
        self.assertEqual(len(names), len(set(n.lower() for n in names)))
        self.assertEqual(NETWORKS[0].title, "Libera.Chat", "Libera comes first")
        for network in NETWORKS:
            with self.subTest(network.name):
                profile = network.profile("Lisa", network.channel)
                boxes = {"name": profile.name, "server": profile.server, "port": str(profile.port)}
                boxes |= {"nick": profile.nick, "channels": profile.channels}
                checked, problem, _box = validate_profile(boxes, [])
                self.assertIsNone(problem)
                self.assertEqual(checked, profile)
                self.assertEqual(network.port, 6697, "a secure port")
                self.assertTrue(network.channel.startswith("#"))
                self.assertTrue(network.describe().startswith(network.title + ": "))

    def test_libera_is_the_old_default(self):
        default = ServerProfile()
        self.assertEqual((NETWORKS[0].name, NETWORKS[0].address), (default.name, default.server))

    def test_with_network_keeps_the_rest(self):
        servers = (ServerProfile(nick="Lisa", id="abc", channels=""), ServerProfile(name="Other", id="def"))
        changed = first_run.with_network(replace(DEFAULT_SETTINGS, servers=servers), NETWORKS[1], "#oftc")
        first = changed.servers[0]
        self.assertEqual((first.name, first.server, first.channels), ("OFTC", "irc.oftc.net", "#oftc"))
        self.assertEqual((first.nick, first.id), ("Lisa", "abc"))
        self.assertEqual(changed.servers[1], servers[1])


class ServersTabTests(unittest.TestCase):
    def setUp(self):
        servers = (ServerProfile(nick="Lisa", id="abc"),)
        self.dialog = SettingsDialog(None, replace(DEFAULT_SETTINGS, servers=servers))  # pyright: ignore[reportArgumentType]
        self.addCleanup(self.dialog.Destroy)
        self.shown: list[ServerProfile] = []

    def answer(self, dialog):
        """The server window: shows the network's details, and OK."""
        self.shown.append(dialog.result or ServerProfile(name=dialog.name_box.GetValue()))
        dialog.on_ok(mock.Mock())
        return wx.ID_OK

    def add(self, network):
        with (
            mock.patch.object(settings_dialog, "choose_network", return_value=network),
            mock.patch.object(ServerDialog, "ShowModal", lambda dialog: self.answer(dialog)),
        ):
            self.dialog.on_add_network(None)

    def test_the_button(self):
        self.assertEqual(self.dialog.add_network_button.GetLabel(), "Add from the list of net&works...")
        check_labels(self, self.dialog)

    def test_adding_a_network(self):
        self.add(NETWORKS[2])
        added = self.dialog.servers[-1]
        self.assertEqual((added.name, added.server, added.port), ("Rizon", "irc.rizon.net", 6697))
        self.assertEqual((added.nick, added.channels), ("Lisa", "#rizon"), "your nickname, and its channel")
        self.assertTrue(added.id and added.id != "abc")
        self.assertEqual(self.dialog.server_list.GetSelection(), 1)

    def test_a_name_already_taken_stays_in_the_window(self):
        with mock.patch("wx.MessageBox") as box:
            self.add(NETWORKS[0])  # Libera is there already
        self.assertEqual(len(self.dialog.servers), 1)
        self.assertIn("already has that name", box.call_args[0][0])

    def test_cancelling_adds_nothing(self):
        self.add(None)
        self.assertEqual(len(self.dialog.servers), 1)
        self.assertEqual(self.shown, [])


class ProblemTests(unittest.TestCase):
    def test_what_is_checked(self):
        good = ("lisa@example.com", "secret1", "secret1")
        self.assertIsNone(register_problem(*good))
        for email in ("", "lisa", "lisa@example", "@example.com", "li sa@example.com"):
            self.assertEqual(register_problem(email, "secret1", "secret1")[1], "email", email)  # pyright: ignore[reportOptionalSubscript]
        for password in ("short", "has space"):
            self.assertEqual(register_problem(good[0], password, password)[1], "password")  # pyright: ignore[reportOptionalSubscript]
        self.assertEqual(register_problem(good[0], "secret1", "secret2")[1], "again")  # pyright: ignore[reportOptionalSubscript]

    def test_labels(self):
        dialog = RegisterDialog(None, "Apple", "Local")
        self.addCleanup(dialog.Destroy)
        check_labels(self, dialog)
        self.assertEqual(dialog.GetTitle(), "Register Apple on Local")


class RegisterCommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.typed = ("lisa@example.com", "secret1", "secret1")
        self.registering = []

    def show_modal(self, dialog):
        if isinstance(dialog, RegisterDialog):
            self.registering.append(dialog.GetTitle())
            if not self.typed:
                return wx.ID_CANCEL
            for box, text in zip(
                (dialog.email_box, dialog.password_box, dialog.again_box), self.typed, strict=True
            ):
                box.SetValue(text)
            dialog.on_register(mock.Mock())
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_registering(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/register")
        settle()
        self.assertEqual(self.registering, ["Register Apple on Local"])
        self.assertEqual(conn.sent, ["PRIVMSG NickServ :REGISTER secret1 lisa@example.com"])
        saved = self.saved[-1].servers[0]
        self.assertEqual((saved.password, saved.account), ("secret1", ""))
        self.assertEqual(conn.profile.password, "secret1", "used when it next connects")
        self.assertEqual(self.frame.settings.servers[0].password, "secret1")
        said = " ".join(self.speaker.spoken)
        self.assertIn("Asked NickServ to register Apple, with lisa@example.com", said)
        self.assertNotIn("secret1", said + " ".join(self.lines()), "the password is never shown")

    def test_a_different_nickname_becomes_the_login_name(self):
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h NICK Pear")
        self.frame.commands.handle("/register")
        self.assertEqual(self.saved[-1].servers[0].account, "Pear")

    def test_not_connected(self):
        self.frame.commands.handle("/register")
        settle()
        self.assertEqual(self.registering, [])
        self.assertIn("Connect to the server first", " ".join(self.speaker.spoken))

    def test_a_mistake_keeps_the_window_open(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.typed = ("lisa@example.com", "secret1", "secret2")
        self.frame.commands.handle("/register")
        self.assertEqual(conn.sent, [])
        self.assertIn("MessageBox: Check what you typed", self.shown)

    def test_cancelling(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.typed = ()
        self.frame.commands.handle("/register")
        self.assertEqual(conn.sent, [])
        self.assertEqual(self.saved, [])

    def test_the_menu(self):
        self.assertIn("/register", self.frame.menu_commands.values())


if __name__ == "__main__":
    unittest.main()
