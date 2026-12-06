"""Tools for channel operators (release 2.8): network/channel_settings.py, the
channel settings window (Control+R, /channelsettings), /ban, and the people
list's Ban and Kick with a reason."""

import unittest
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)
from support import FakeFrame, make_connection, registered

from simple_irc.network.channel_settings import ChannelState, mode_lines, read_modes
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui.channel_settings_window import ChannelSettingsDialog
from test_window import WindowTestCase, check_labels, settle


def gathered(conn, *lines):
    for line in lines:
        conn.handle_line(line)
    return (
        conn.frame.channel_settings_shown[-1] if getattr(conn.frame, "channel_settings_shown", None) else None
    )


class ModesTests(unittest.TestCase):
    def test_reading_modes(self):
        state = ChannelState("#a")
        read_modes(state, "+ntkl", ["secret", "20"])
        self.assertEqual((state.flags, state.key, state.limit), ({"n", "t"}, "secret", 20))
        hidden = ChannelState("#a")
        read_modes(hidden, "+knr", [])  # a key kept from outsiders; r is not shown
        self.assertEqual((hidden.flags, hidden.key), ({"n"}, "*"))

    def test_the_lines_sent(self):
        before = ChannelState(
            "#a", topic="old", flags={"n", "t"}, key="pw", lists={"b": ["x!*@*", "y!*@*"]}, can_change=True
        )
        after = before.copy()
        self.assertEqual(mode_lines(before, after), [])
        after.topic = "new"
        after.flags = {"n", "m", "i"}
        after.key = ""
        after.limit = 30
        after.lists["b"] = ["y!*@*"]
        self.assertEqual(
            mode_lines(before, after),
            [
                "TOPIC #a :new",
                "MODE #a +im-t",
                "MODE #a -k pw",
                "MODE #a +l 30",
                "MODE #a -b x!*@*",
            ],
        )
        self.assertEqual(before.lists["b"], ["x!*@*", "y!*@*"], "the copy is its own")

    def test_a_new_key(self):
        before = ChannelState("#a", key="old")
        after = before.copy()
        after.key = "new"
        self.assertEqual(mode_lines(before, after), ["MODE #a -k old", "MODE #a +k new"])

    def test_the_key(self):
        self.assertIn(("Ctrl+R", "/channelsettings", ""), DEFAULT_KEYS)


class GatheringTests(unittest.TestCase):
    def setUp(self):
        self.conn = registered(make_connection(FakeFrame()))
        self.me = self.conn.nick

    def test_asks_then_opens(self):
        conn, me = self.conn, self.me
        conn.handle_line(f":srv 332 {me} #test :Welcome all")
        conn.handle_line(f":srv 353 {me} = #test :@{me} bob")
        conn.handle_line(f":srv 366 {me} #test :End")
        conn.frame.messages.clear()
        conn.channel_settings.ask("#test")
        self.assertEqual(conn.sent, ["MODE #test", "MODE #test +b", "MODE #test +e", "MODE #test +I"])
        state = gathered(
            conn,
            f":srv 324 {me} #test +nt",
            f":srv 367 {me} #test bad!*@* {me} 1700000000",
            f":srv 368 {me} #test :End of ban list",
            f":srv 349 {me} #test :End of exceptions",
        )
        self.assertIsNone(state, "not until every list is in")
        state = gathered(conn, f":srv 347 {me} #test :End of invites")
        assert state is not None
        self.assertEqual(state.topic, "Welcome all")
        self.assertEqual(state.flags, {"n", "t"})
        self.assertEqual(state.lists, {"b": ["bad!*@*"], "e": [], "I": []})
        self.assertTrue(state.can_change)
        self.assertEqual(conn.frame.messages, [], "the answers are for the window, not the messages")

    def test_lists_refused_and_missing(self):
        conn, me = self.conn, self.me
        conn.handle_line(f":srv 005 {me} CHANMODES=beq,k,l,imnst :are supported")
        conn.handle_line(f":srv 332 {me} #test :Old topic")
        conn.handle_line(f":srv TOPIC #test :New topic")  # noqa: F541
        conn.channel_settings.ask("#test")
        self.assertEqual(conn.sent, ["MODE #test", "MODE #test +b", "MODE #test +e"], "no invite list here")
        state = gathered(
            conn,
            f":srv 324 {me} #test +",
            f":srv 368 {me} #test :End",
            f":srv 482 {me} #test :You're not a channel operator",
        )
        assert state is not None
        self.assertEqual(state.lists, {"b": [], "e": None})
        self.assertFalse(state.can_change)
        self.assertEqual(state.topic, "New topic")

    def test_answers_to_typed_commands_still_shown(self):
        conn, me = self.conn, self.me
        conn.handle_line(f":srv 324 {me} #test +nt")
        conn.handle_line(f":srv 367 {me} #test bad!*@* x 1")
        conn.handle_line(f":srv 482 {me} #test :You're not a channel operator")
        texts = " ".join(m.text for m in conn.frame.messages)
        self.assertIn("Modes for #test: +nt", texts)
        self.assertIn("#test bans: bad!*@*", texts)
        self.assertIn("You're not a channel operator", texts)

    def test_ban_command(self):
        self.conn.commands.handle("ban", "bob")
        self.conn.commands.handle("ban", "#other *!*@bad.example")
        self.assertEqual(self.conn.sent, ["MODE #test +b bob!*@*", "MODE #other +b *!*@bad.example"])


class WindowTests(unittest.TestCase):
    def test_labels_and_not_operator(self):
        state = ChannelState("#a", topic="Hi", flags={"t"}, lists={"b": ["x!*@*"], "e": None})
        dialog = ChannelSettingsDialog(None, state)
        self.addCleanup(dialog.Destroy)
        check_labels(self, dialog)
        self.assertFalse(dialog.topic_box.IsEditable())
        self.assertFalse(dialog.flag_boxes["m"].IsEnabled())
        self.assertFalse(dialog.remove_buttons["b"].IsEnabled())
        self.assertIn("only to operators", dialog.lists["e"].GetString(0))

    def test_removing_and_choosing(self):
        state = ChannelState("#a", flags={"n"}, lists={"b": ["x!*@*", "y!*@*"]}, can_change=True)
        dialog = ChannelSettingsDialog(None, state)
        self.addCleanup(dialog.Destroy)
        dialog.lists["b"].SetSelection(0)
        dialog.remove("b")
        dialog.flag_boxes["m"].SetValue(True)
        dialog.limit_check.SetValue(True)
        dialog.limit_box.SetValue(12)
        self.assertEqual(
            mode_lines(state, dialog.wanted()), ["MODE #a +m", "MODE #a +l 12", "MODE #a -b x!*@*"]
        )
        self.assertEqual(state.lists["b"], ["x!*@*", "y!*@*"])


class ControlRTests(WindowTestCase):
    settings_changes = {"people_list": True}

    def show_modal(self, dialog):
        if isinstance(dialog, ChannelSettingsDialog):
            self.shown.append("ChannelSettingsDialog")
            dialog.flag_boxes["m"].SetValue(True)
            return wx.ID_OK
        return super().show_modal(dialog)

    def test_control_r_sends_the_change(self):
        conn = self.sign_in()
        conn.handle_line(":srv MODE #test +o Apple")
        conn.sent.clear()
        self.frame.shortcuts.run("/channelsettings")
        self.assertEqual(conn.sent[0], "MODE #test")
        for line in (
            ":srv 324 Apple #test +nt",
            ":srv 368 Apple #test :End",
            ":srv 349 Apple #test :End",
            ":srv 347 Apple #test :End",
        ):
            conn.handle_line(line)
        conn.sent.clear()
        settle()
        self.assertIn("ChannelSettingsDialog", self.shown)
        self.assertEqual(conn.sent, ["MODE #test +m"])

    def test_not_in_a_channel(self):
        self.frame.commands.handle("/channelsettings")
        self.assertNotIn("ChannelSettingsDialog", self.shown)

    def menu_labels(self):
        menu = self.frame.people.menu()
        labels = [item.GetItemLabel() for item in menu.GetMenuItems() if not item.IsSeparator()]
        menu.Destroy()
        return labels

    def test_operator_choices_shown_by_default(self):
        self.sign_in()
        self.assertIn("&Ban from the channel...", self.menu_labels())

    def test_ban_and_kick_ask_first(self):
        conn = self.sign_in()
        people = self.frame.people
        with (
            mock.patch.object(people, "place", return_value=(conn, "#test")),
            mock.patch.object(people, "chosen", return_value="carol"),
        ):
            conn.sent.clear()
            people.act("/ban {nick}")
            people.act("/kick {nick} {reason}")
        self.assertIn("MessageBox: Ban", self.shown)
        self.assertEqual(conn.sent, ["MODE #test +b carol!*@*", "KICK #test carol :script alias"])


class OperatorOnlyMenuTests(WindowTestCase):
    settings_changes = {"people_list": True, "op_menu_when_op": True}

    def menu_labels(self):
        menu = self.frame.people.menu()
        labels = [item.GetItemLabel() for item in menu.GetMenuItems() if not item.IsSeparator()]
        menu.Destroy()
        return labels

    def test_hidden_until_you_are_an_operator(self):
        conn = self.sign_in()
        self.assertNotIn("&Ban from the channel...", self.menu_labels())
        self.assertNotIn("&Kick from the channel", self.menu_labels())
        self.assertIn("&Talk privately\tCtrl+Q", self.menu_labels())
        conn.handle_line(":srv MODE #test +o Apple")
        self.assertIn("&Ban from the channel...", self.menu_labels())


if __name__ == "__main__":
    unittest.main()
