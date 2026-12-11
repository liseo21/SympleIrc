"""Shortcut keys for just about everything, and choosing your own
(settings/key_bindings.py, shortcuts.py, /keys, /bind and /unbind)."""

import unittest

import wx

import support

from simple_irc.settings.key_bindings import (
    DEFAULT_KEYS,
    FINISH,
    clean_bindings,
    key_table,
    parse_key,
    refused,
    spoken_key,
    with_binding,
)
from test_window import WindowTestCase, settle


class KeyTextTests(unittest.TestCase):
    def test_ways_of_writing_a_key(self):
        for typed, kept in (
            ("Ctrl+Shift+J", "Ctrl+Shift+J"),
            ("control shift j", "Ctrl+Shift+J"),
            ("Shift+Control+j", "Ctrl+Shift+J"),
            ("ctrl-page up", "Ctrl+PageUp"),
            ("Ctrl+PgDn", "Ctrl+PageDown"),
            ("f5", "F5"),
            ("alt 3", "Alt+3"),
            ("Ctrl+Tab", "Ctrl+Tab"),
        ):
            with self.subTest(typed):
                self.assertEqual(parse_key(typed), kept)

    def test_not_keys(self):
        for typed in ("", "Ctrl", "Ctrl+Shift", "Ctrl+Home", "Ctrl+é", "Ctrl+JK", "F13", "Ctrl+Up"):
            with self.subTest(typed):
                self.assertIsNone(parse_key(typed))

    def test_said_with_control_in_full(self):
        self.assertEqual(spoken_key("Ctrl+Shift+J"), "Control+Shift+J")

    def test_keys_that_are_kept_clear(self):
        for key in (
            "J", "Shift+J", "Tab", "Shift+Tab", "Alt+J", "Alt+F4", "F10", "Shift+F10", "Alt+Tab",
            "Ctrl+A", "Ctrl+C", "Ctrl+V", "Ctrl+X", "Ctrl+Z", "Ctrl+Y", "Ctrl+Q", "Ctrl+P",
            "Ctrl+Alt+J", "Ctrl+Alt+Shift+1", "Ctrl+,",
        ):  # fmt: skip
            with self.subTest(key):
                self.assertIsNotNone(refused(key))
        for key in ("Ctrl+Shift+C", "Ctrl+Shift+Q", "Ctrl+K", "F5", "Shift+F3", "Alt+5", "Ctrl+Shift+Tab"):
            with self.subTest(key):
                self.assertIsNone(refused(key))

    def test_the_keys_it_comes_with(self):
        keys = [key for key, _, _ in DEFAULT_KEYS]
        self.assertEqual(len(keys), len(set(keys)), "two commands on one key")
        self.assertGreaterEqual(len(keys), 55)
        for key, command, group in DEFAULT_KEYS:
            with self.subTest(key):
                self.assertEqual(parse_key(key), key, "written the way keys are kept")
                self.assertIsNone(refused(key), "a key typing or NVDA needs")
                self.assertIn(group, ("", "repeat", "window"))
                name = command[1:].split(" ", 1)[0]
                self.assertIn(name, support.typed_command_names())

    def test_your_choices_go_on_top(self):
        yours = (("Ctrl+Shift+J", ""), ("Ctrl+Shift+Z", "/msg nickserv ..."), ("Ctrl+1", "/help"))
        table = {key: (command, group) for key, command, group in key_table(yours)}
        self.assertNotIn("Ctrl+Shift+J", table)  # unbound
        self.assertEqual(table["Ctrl+Shift+Z"], ("/msg nickserv ...", ""))
        self.assertEqual(table["Ctrl+1"], ("/help", ""))  # yours, so always on
        self.assertEqual(table["Ctrl+2"], ("/repeat 2", "repeat"))

    def test_putting_a_key_back_forgets_it(self):
        bindings = with_binding((), "Ctrl+Shift+T", "/help")
        self.assertEqual(bindings, (("Ctrl+Shift+T", "/help"),))
        self.assertEqual(with_binding(bindings, "Ctrl+Shift+T", "/topic"), ())
        self.assertEqual(with_binding((), "Ctrl+Shift+Z", ""), ())  # it already did nothing

    def test_settings_file_is_checked_again(self):
        raw = [
            ["control shift z", "/msg  nickserv   ..."],
            ["Ctrl+C", "/help"],  # typing needs it
            ["Ctrl+Shift+Y", "help"],  # not a slash command
            ["not a key", "/help"],
            ["Ctrl+Shift+T", "/topic"],  # as it came
            ["F1", ""],
            ["F2"],
            [1, 2],
            "Ctrl+K",
        ]
        self.assertEqual(clean_bindings(raw), (("Ctrl+Shift+Z", "/msg nickserv ..."), ("F1", "")))
        self.assertEqual(clean_bindings("junk"), ())

    def test_the_settings_file_keeps_them(self):
        from simple_irc.settings.settings_store import settings_from_data

        settings = settings_from_data({"key_bindings": [["Ctrl+Shift+Z", "/whois ..."]]})
        self.assertEqual(settings.key_bindings, (("Ctrl+Shift+Z", "/whois ..."),))


class KeyWindowTests(WindowTestCase):
    def press(self, key):
        shortcuts = self.frame.shortcuts
        found = [item_id for item_id, k in shortcuts.keys.items() if k == key]
        self.assertEqual(len(found), 1, f"{key} is not a shortcut")
        self.assertTrue(self.frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, found[0])))
        settle()

    def typed(self, text):
        self.frame.commands.handle(text)
        settle()

    def test_the_command_list_is_complete(self):
        from simple_irc.network.connection_commands import CONNECTION_COMMANDS
        from simple_irc.ui.typed_commands import COMMANDS

        self.assertEqual(set(COMMANDS), support.typed_command_names() - set(CONNECTION_COMMANDS))

    def test_a_key_that_needs_more_puts_the_command_in_the_typing_box(self):
        box = self.frame.input_box
        box.SetValue("#apples")
        self.press("Ctrl+Shift+J")
        self.assertEqual(box.GetValue(), "/join #apples")
        self.assertEqual(box.GetInsertionPoint(), len("/join "))
        self.press("Ctrl+Shift+J")  # not twice
        self.assertEqual(box.GetValue(), "/join #apples")
        self.assertFalse(any("#apples" in line for line in self.lines()), "nothing was sent")

    def test_a_key_that_tells_you_something_runs_at_once(self):
        self.press("F1")
        self.assertTrue(self.speaker.spoken[-1].startswith("Commands:"))

    def test_bind(self):
        self.typed("/bind Control+Shift+Z /msg nickserv ...")
        self.assertEqual(self.speaker.spoken[-1], "Control+Shift+Z now does /msg nickserv ...")
        self.assertEqual(self.saved[-1].key_bindings, (("Ctrl+Shift+Z", "/msg nickserv ..."),))
        self.press("Ctrl+Shift+Z")
        self.assertEqual(self.frame.input_box.GetValue(), "/msg nickserv ")

    def test_bind_says_what_a_key_did(self):
        self.typed("/bind ctrl shift t /help")
        self.assertEqual(self.speaker.spoken[-1], "Control+Shift+T now does /help. It was /topic.")
        self.press("Ctrl+Shift+T")
        self.assertTrue(self.speaker.spoken[-1].startswith("Commands:"))

    def test_bind_a_script_alias(self):
        self.typed("/bind Alt+Shift+F12 /hi")
        self.assertEqual(self.speaker.spoken[-1], "Alt+Shift+F12 now does /hi.")
        self.press("Alt+Shift+F12")
        self.assertIn("script alias works", self.lines()[-1])

    def test_bind_refuses(self):
        before = len(self.saved)
        for typed, said in (
            ("/bind", "Usage: /bind key /command"),
            ("/bind Control+Shift+Z", "Usage: /bind key /command"),
            ("/bind Banana /help", "Banana is not a key I know."),
            ("/bind Control+C /help", "Control+C is needed for typing"),
            ("/bind Control+Alt+H /help", "Control+Alt keys are left for NVDA"),
            ("/bind Control+Shift+Z /nonsense", "/nonsense is not a command."),
        ):
            with self.subTest(typed):
                self.typed(typed)
                self.assertTrue(self.speaker.spoken[-1].startswith(said), self.speaker.spoken[-1])
        self.assertEqual(len(self.saved), before, "nothing was saved")

    def test_old_keys_are_let_go(self):
        old_ids = list(self.frame.shortcuts.commands)
        self.typed("/bind F2 /help")
        for item_id in old_ids:
            self.assertNotIn(item_id, self.frame.shortcuts.commands)
            # Nothing answers an old key any more, so they do not pile up.
            self.assertFalse(self.frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, item_id)))

    def test_unbind_and_reset(self):
        count = len(self.frame.shortcuts.commands)
        self.typed("/unbind F1")
        self.assertEqual(self.speaker.spoken[-1], "F1 no longer does /help. /keys reset puts every key back.")
        self.assertNotIn("F1", self.frame.shortcuts.keys.values())
        self.assertEqual(len(self.frame.shortcuts.commands), count - 1, "the old keys are gone")
        self.typed("/unbind F1")
        self.assertEqual(self.speaker.spoken[-1], "F1 already does nothing.")
        self.typed("/keys F1")
        self.assertEqual(self.speaker.spoken[-1], "F1 does nothing.")
        self.typed("/keys reset")
        self.assertEqual(self.speaker.spoken[-1], "Every key is back as it came.")
        self.assertEqual(self.saved[-1].key_bindings, ())
        self.assertIn("F1", self.frame.shortcuts.keys.values())
        self.assertEqual(len(self.frame.shortcuts.commands), count)

    def test_keys_lists_every_key(self):
        before = len(self.lines())
        self.typed("/keys")
        settle()
        table = key_table(())
        listed = [line.split(" ", 1)[1] for line in self.lines()[before:]]  # without the time
        self.assertIn("Control+Shift+J: /join ...", listed)
        self.assertIn("Alt+3: /window 3 (off in settings)", listed)
        self.assertTrue(self.speaker.spoken[-1].startswith(f"{len(table)} shortcut keys"))
        self.typed("/keys control j")
        self.assertEqual(self.speaker.spoken[-1], "Control+J: /jump")

    def test_speak_next(self):
        self.sign_in()
        self.typed("/channel #test")
        said = []
        for _ in range(3):
            self.press("Ctrl+Shift+B")
            said.append(self.speaker.spoken[-1])
        self.assertEqual(
            said,
            [
                "In #test, only messages that mention you are spoken.",
                "Nothing in #test is spoken.",
                "Everything in #test is spoken.",
            ],
        )

    def test_every_finish_key_names_a_command(self):
        for key, command, _ in key_table(()):
            if command.endswith(FINISH):
                with self.subTest(key):
                    self.assertTrue(self.frame.commands.is_command(command[1:].split(" ", 1)[0]))


if __name__ == "__main__":
    unittest.main()
