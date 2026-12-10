"""Finding any action by name (release 2.1): ui/actions.py, the actions window,
Control+K and /actions."""

import unittest

import wx

import support  # noqa: F401  (finds the program)

from simple_irc.network.connection_commands import CONNECTION_COMMANDS
from simple_irc.settings.key_bindings import DEFAULT_KEYS, FINISH
from simple_irc.ui.actions import ACTIONS, Action, all_actions, search
from simple_irc.ui.actions_dialog import ActionsDialog
from simple_irc.ui.typed_commands import COMMANDS
from test_window import WindowTestCase, check_labels


def first_word(command):
    return command[1:].split(" ", 1)[0]


class ListTests(unittest.TestCase):
    def test_every_command_has_an_action(self):
        described = {first_word(command) for command, _ in ACTIONS}
        for name in (*COMMANDS, *CONNECTION_COMMANDS):
            self.assertIn(name, described, f"/{name} has no action")

    def test_every_key_has_an_action(self):
        listed = {command for command, _ in ACTIONS}
        for key, command, _ in DEFAULT_KEYS:
            self.assertIn(command, listed, f"{key} runs {command}, which has no action")

    def test_each_is_listed_once(self):
        commands = [command for command, _ in ACTIONS]
        self.assertEqual(len(commands), len(set(commands)))
        descriptions = [description for _, description in ACTIONS]
        self.assertEqual(len(descriptions), len(set(descriptions)))

    def test_how_one_is_read(self):
        self.assertEqual(
            Action("/join ...", "Join a channel", "Ctrl+Shift+J").describe(),
            "Join a channel, Control+Shift+J (/join)",
        )
        self.assertEqual(
            Action("/channels", "List the channels you are in").describe(),
            "List the channels you are in (/channels)",
        )

    def test_keys_are_found(self):
        actions = {action.command: action for action in all_actions(())}
        self.assertEqual(actions["/actions"].key, "Ctrl+K")
        self.assertEqual(actions["/soundvolume up"].key, "Ctrl+F8")
        self.assertEqual(actions["/repeat 3"].key, "Ctrl+3")
        self.assertEqual(actions["/window 2"].key, "Alt+2")
        self.assertEqual(actions["/names"].key, "")

    def test_your_own_keys(self):
        actions = {
            a.command: a for a in all_actions((("F2", "/join #python"), ("Ctrl+K", ""), ("Ctrl+G", "/links")))
        }
        self.assertEqual(actions["/join #python"], Action("/join #python", "Your key", "F2"))
        self.assertEqual(actions["/actions"].key, "", "you took Control+K away")
        self.assertEqual(actions["/links"].key, "Ctrl+L", "the first key is said")

    def test_keys_that_are_switched_off(self):
        actions = {a.command: a for a in all_actions((), repeat_keys=False, window_keys=False)}
        self.assertEqual(actions["/repeat 3"].key, "")
        self.assertEqual(actions["/window 2"].key, "")
        self.assertEqual(actions["/links"].key, "Ctrl+L")

    def test_searching(self):
        actions = all_actions(())
        self.assertEqual(
            [a.command for a in search(actions, "SOUNDVOL")], ["/soundvolume down", "/soundvolume up"]
        )
        self.assertEqual([a.command for a in search(actions, "pack louder")], ["/soundvolume up"])
        self.assertEqual([a.command for a in search(actions, "control+k")], ["/actions"])
        self.assertEqual(search(actions, "zzz"), [])
        self.assertEqual(len(search(actions, "  ")), len(actions))


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.dialog = ActionsDialog(None, all_actions(()))
        self.addCleanup(self.dialog.Destroy)

    def type(self, text):
        self.dialog.search_box.SetValue(text)

    def test_labels(self):
        check_labels(self, self.dialog)
        self.assertEqual(self.dialog.list_label.GetLabel(), f"&Actions: all {len(all_actions(()))}")

    def test_typing_narrows_it(self):
        self.type("pack louder")
        self.assertEqual(self.dialog.action_list.GetCount(), 1)
        self.assertEqual(self.dialog.list_label.GetLabel(), "&Actions: 1 match")
        self.assertEqual(self.dialog.action_list.GetSelection(), 0, "the first is chosen")
        self.type("sound")
        self.assertIn("matches", self.dialog.list_label.GetLabel())
        self.type("zzz")
        self.assertEqual(self.dialog.list_label.GetLabel(), "&Actions: none match")
        self.assertFalse(self.dialog.do_button.IsEnabled())

    def test_opened_already_searched(self):
        dialog = ActionsDialog(None, all_actions(()), "pack louder")
        self.addCleanup(dialog.Destroy)
        self.assertEqual(dialog.action_list.GetCount(), 1)


class ActionsCommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.search_for = ""
        self.opened = []

    def show_modal(self, dialog):
        if isinstance(dialog, ActionsDialog):
            self.opened.append(dialog.search_box.GetValue())
            if not self.search_for:
                return wx.ID_CANCEL
            dialog.search_box.SetValue(self.search_for)
            dialog.do()
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_doing_an_action(self):
        self.search_for = "speak new messages"
        speaking = self.frame.settings.speak_new
        self.frame.commands.handle("/actions")
        self.assertEqual(self.opened, [""])
        self.assertEqual(self.frame.settings.speak_new, not speaking, "/speech ran")

    def test_one_that_needs_more_is_put_in_the_typing_box(self):
        self.search_for = "join a channel"
        self.frame.commands.handle("/actions")
        self.assertEqual(self.frame.input_box.GetValue(), "/join ")

    def test_opened_already_searched(self):
        self.frame.commands.handle("/actions sound")
        self.assertEqual(self.opened, ["sound"])

    def test_closing_does_nothing(self):
        self.frame.commands.handle("/actions")
        self.assertEqual(self.frame.input_box.GetValue(), "")

    def test_the_key_and_the_menu(self):
        self.assertIn(("Ctrl+K", "/actions", ""), DEFAULT_KEYS)
        self.assertIn("/actions", self.frame.menu_commands.values())
        self.assertFalse("/actions".endswith(FINISH))


if __name__ == "__main__":
    unittest.main()
