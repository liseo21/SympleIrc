"""The release install checks (version 40): the program's first run on a new
computer, and settings files left by older versions, and by newer ones."""

import json
import os
import tempfile
import unittest
from dataclasses import fields, replace
from unittest import mock

import support

from simple_irc.settings.key_bindings import DEFAULT_KEYS, key_table
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    ServerProfile,
    read_settings,
    save_settings,
    settings_path,
)


class FolderTestCase(unittest.TestCase):
    """Each test gets a SimpleIRC folder of its own, empty to start with."""

    def setUp(self):
        base = tempfile.mkdtemp(prefix="install-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": base}))

    def write(self, data):
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def on_disk(self):
        return settings_path().read_text(encoding="utf-8")


class FirstRunTests(FolderTestCase):
    def test_no_settings_file(self):
        self.assertFalse(settings_path().exists())
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertEqual(len(settings.servers), 1, "a server to start from")
        self.assertEqual(replace(settings, servers=DEFAULT_SETTINGS.servers), DEFAULT_SETTINGS)
        self.assertFalse(settings_path().exists(), "nothing is written until you change something")

    def test_new_features_start_off(self):
        # "Give people a choice": what changes how the window looks or speaks is
        # off until you switch it on.
        for name in ("buffers", "speak_shown_only", "people_list", "chat_logs", "show_times", "speak_own"):
            with self.subTest(name):
                self.assertFalse(getattr(DEFAULT_SETTINGS, name))
        self.assertEqual(key_table(DEFAULT_SETTINGS.key_bindings), list(DEFAULT_KEYS))

    def test_first_save_and_read_back(self):
        settings, _ = read_settings()
        self.assertTrue(save_settings(settings))
        again, problem = read_settings()
        self.assertEqual((again, problem), (settings, ""))


class UpgradeTests(FolderTestCase):
    def test_from_the_one_server_versions(self):
        self.write({"server": "irc.libera.chat", "port": 6697, "nick": "Apple", "channels": "#a"})
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        (server,) = settings.servers
        self.assertEqual(
            (server.server, server.port, server.nick, server.channels),
            ("irc.libera.chat", 6697, "Apple", "#a"),
        )

    def test_a_plain_password_from_before_locking(self):
        self.write(
            {
                "servers": [
                    {"name": "Libera", "server": "irc.libera.chat", "nick": "Apple", "password": "pw-1"}
                ]
            }
        )
        settings, _ = read_settings()
        self.assertEqual(settings.servers[0].password, "pw-1")
        self.assertNotIn("pw-1", self.on_disk(), "locked straight away")

    def test_from_before_the_newer_settings(self):
        # As a file from around version 20 looked: servers, and a few switches.
        old = {
            "servers": [
                {
                    "name": "Libera",
                    "server": "irc.libera.chat",
                    "port": 6697,
                    "nick": "Apple",
                    "channels": "#a",
                }
            ],
            "sounds": False,
            "repeat_shortcuts": True,
            "review_buffer": True,
        }
        self.write(old)
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertEqual(settings.servers[0].name, "Libera")
        self.assertFalse(settings.sounds)
        for f in fields(DEFAULT_SETTINGS):
            if f.name not in old:
                with self.subTest(f.name):
                    self.assertEqual(getattr(settings, f.name), getattr(DEFAULT_SETTINGS, f.name))

    def test_from_a_newer_version(self):
        # Going back to this version after trying a newer one: what it does not
        # know is left out, and everything it knows is kept.
        self.write(
            {
                "servers": [
                    {
                        "name": "Libera",
                        "server": "irc.libera.chat",
                        "port": 6697,
                        "nick": "Apple",
                        "channels": "#a",
                        "colour": "blue",
                    }
                ],
                "people_list": True,
                "key_bindings": [["Ctrl+Shift+H", "/msg nickserv ..."], ["Ctrl+Shift+Y", "/newcommand"]],
                "something_new": {"a": 1},
            }
        )
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertTrue(settings.people_list)
        self.assertEqual(settings.servers[0].channels, "#a")
        # A key for a command this version lacks is kept: it says it is unknown when pressed.
        self.assertIn(("Ctrl+Shift+H", "/msg nickserv ..."), settings.key_bindings)

    def test_every_setting_survives_saving(self):
        changed: dict[str, object] = {
            f.name: not getattr(DEFAULT_SETTINGS, f.name)
            for f in fields(DEFAULT_SETTINGS)
            if isinstance(getattr(DEFAULT_SETTINGS, f.name), bool)
        }
        changed.update(
            servers=(replace(ServerProfile(), name="Libera", password="pw-2", id="lib1"),),
            ignored=("eve",),
            scripts_raw_allowed=("hi.mrc",),
            mention_words=("lisa",),
            place_speech=(("lib1", "#a", "off"),),
            key_bindings=(("Ctrl+Shift+H", "/whois ..."), ("F1", "")),
            sound_pack="Birds",
            dcc_folder=r"C:\Files",
            dcc_ports="5000-5010",
            dcc_address="203.0.113.7",
            event_sounds=(("join", "off"), ("leave", "standard")),
            pack_volumes=(("standard", 60),),
            place_sounds=(("lib1", "#busy", "mentions"),),
            notify_list=(("lib1", "bob"),),
            away_minutes=10,
            away_message="Out",
        )
        settings = replace(DEFAULT_SETTINGS, **changed)
        self.assertTrue(save_settings(settings))
        self.assertNotIn("pw-2", self.on_disk())
        self.assertEqual(read_settings(), (settings, ""))

    def test_a_damaged_file_is_kept(self):
        settings_path().parent.mkdir(parents=True, exist_ok=True)
        settings_path().write_text("{not json", encoding="utf-8")
        settings, problem = read_settings()
        self.assertIn("settings.broken.json", problem)
        self.assertEqual(
            (settings_path().parent / "settings.broken.json").read_text(encoding="utf-8"), "{not json"
        )


if __name__ == "__main__":
    unittest.main()
