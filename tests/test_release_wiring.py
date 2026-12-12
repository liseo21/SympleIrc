"""The release wiring check (version 40), in the real window built hidden:
every program command with every kind of junk after it, every setting reachable
from the settings window or a command, and every command in /help."""

import re
import unittest
from dataclasses import fields

import support

from simple_irc.network.connection_commands import CONNECTION_COMMANDS
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui.typed_commands import COMMANDS, HELP
from test_robustness import ARGUMENTS
from test_window import WindowTestCase, settle

# Extra junk for the version 39 commands: keys written every odd way.
KEY_JUNK = [
    "Control+",
    "+",
    "++J",
    "Ctrl+Shift+J /",
    "F99 /help",
    "Ctrl+J //help",
    "reset now",
    "Alt+F4 /quit",
]


class EveryCommandWithJunkTests(WindowTestCase):
    def test_program_commands(self):
        self.sign_in()
        for command in COMMANDS:
            if command == "quit":
                continue  # closes the window; CommandTests covers it
            arguments = ARGUMENTS + (KEY_JUNK if command in ("bind", "unbind", "keys") else [])
            for argument in arguments:
                with self.subTest(command=command, argument=argument[:20]):
                    self.frame.commands.handle(f"/{command} {argument}")
            settle()
        # Junk never became a key: /bind refused it, or /keys reset put them back.
        for key in self.frame.settings.key_bindings:
            self.assertTrue(key[1] == "" or key[1].startswith("/"), key)

    def test_typed_into_the_box(self):
        # The same, the way you would: typed, then Enter.
        box = self.frame.input_box
        for argument in KEY_JUNK + ["\x00", "a" * 600]:
            for command in ("bind", "unbind", "keys", "speak"):
                box.SetValue(f"/{command} {argument}")
                self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()


class EverySettingReachableTests(unittest.TestCase):
    """Each setting can be changed by you: in the settings window, or by a command."""

    BY_COMMAND = {
        "servers": "the settings window's server list",
        "ignored": "/ignore",
        "scripts_raw_allowed": "/scriptraw",
        "place_speech": "/speak",
        "channel_noise": "/channelnoise",
        "place_sounds": "/channelsound",
        "notify_list": "/notify",
        "key_bindings": "/bind",
        "mention_words": "the settings window",
        "place_mentions": "/channelwords",
        "place_voices": "/channelvoice",
        "phrases": "/phrase",
        "quiet_hours": "/quiethours",
        "hushed": "/hush",
        "speak_words": "/speakwords",
        "person_sounds": "/personsound",
        "hidden_words": "/hidewords",
        "now_playing_words": "/nowplaying",
        "todos": "/todo",
        "recent_emoji": "/emoji",
        "auto_fixes": "/autofix",
        "send_wait": "/sendwait",
        "last_place": "closing the program, with start where you left off ticked",
        "typed_lines": "closing the program, with remember what I typed ticked",
        "slap_words": "/slap",
        "place_notes": "/channelnote",
        "person_notes": "/personnote",  # release 4.93
        "person_voices": "/personvoice",  # release 4.94
        "pinned": "/pin",
    }

    def test_every_setting(self):
        import inspect

        from simple_irc.ui.settings_dialog import SettingsDialog

        source = inspect.getsource(SettingsDialog)
        for f in fields(DEFAULT_SETTINGS):
            with self.subTest(f.name):
                self.assertTrue(
                    f"{f.name}=" in source or f.name in self.BY_COMMAND,
                    f"nothing changes {f.name}",
                )
        for where in self.BY_COMMAND.values():
            if where.startswith("/"):
                self.assertIn(where[1:], COMMANDS)


class HelpTests(unittest.TestCase):
    def test_every_command_is_in_the_help(self):
        spoken = HELP.lower()
        for command in sorted(support.typed_command_names() | set(CONNECTION_COMMANDS)):
            with self.subTest(command):
                self.assertTrue(re.search(rf"(slash |/){command}\b", spoken), f"/{command} is not in /help")


if __name__ == "__main__":
    unittest.main()
