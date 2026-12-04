"""Loading, saving and checking settings (settings_store.py), and the
connection log (log.py)."""

import json
import logging
import unittest
from dataclasses import replace
from pathlib import Path

import support

from simple_irc.settings.log import MAX_BYTES, setup_logging
from simple_irc.settings.settings_store import (
    DEFAULT_PROFILE,
    default_name,
    load_settings,
    save_settings,
    settings_path,
    validate_profile,
)


def write_settings(data):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        if isinstance(data, str):
            handle.write(data)
        else:
            json.dump(data, handle)


class SettingsTestCase(unittest.TestCase):
    def setUp(self):
        settings_path().unlink(missing_ok=True)


class PathTests(SettingsTestCase):
    def test_settings_live_in_the_test_folder(self):
        # Guards every other test: nothing may touch the real settings.
        self.assertTrue(settings_path().is_relative_to(support.TEST_APPDATA))


class LoadTests(SettingsTestCase):
    def test_first_run_uses_the_default_server(self):
        settings = load_settings()
        self.assertEqual(len(settings.servers), 1)
        server = settings.servers[0]
        for key in ("name", "server", "port", "nick", "autoconnect", "account", "password"):
            self.assertEqual(getattr(server, key), getattr(DEFAULT_PROFILE, key))
        self.assertEqual(server.channels, "##apple-test")
        self.assertTrue(server.id)
        self.assertTrue(settings.sounds)
        self.assertFalse(settings.quiet_mode)

    def test_damaged_file_falls_back_to_defaults(self):
        # Recorded as it is today: no warning, and the server list is replaced
        # by the default (bug 5 in the audit).
        write_settings("{ this is not json")
        settings = load_settings()
        self.assertEqual([s.name for s in settings.servers], ["Libera"])

    def test_old_single_server_settings_are_carried_over(self):
        write_settings(
            {"server": "irc.oftc.net", "port": 6697, "nick": "bob", "channels": "debian", "sounds": False}
        )
        settings = load_settings()
        self.assertEqual(len(settings.servers), 1)
        server = settings.servers[0]
        self.assertEqual(server.name, "Oftc")
        self.assertEqual(server.server, "irc.oftc.net")
        self.assertEqual(server.nick, "bob")
        self.assertEqual(server.channels, "#debian")
        self.assertFalse(settings.sounds)

    def test_wrong_types_fall_back_one_by_one(self):
        write_settings(
            {
                "sounds": "yes",
                "quiet_mode": True,
                "servers": [
                    {
                        "name": "A",
                        "server": "irc.a.net",
                        "port": "6697",
                        "nick": "has space",
                        "autoconnect": 1,
                    }
                ],
            }
        )
        settings = load_settings()
        self.assertTrue(settings.sounds)  # "yes" is not a bool
        self.assertTrue(settings.quiet_mode)
        server = settings.servers[0]
        self.assertEqual(server.port, 6697)  # a string is not accepted
        self.assertEqual(server.nick, "Apple")  # spaces are not allowed
        self.assertTrue(server.autoconnect)  # 1 is not a bool, so the default

    def test_bad_port_number(self):
        write_settings({"servers": [{"server": "irc.a.net", "port": 99999}]})
        self.assertEqual(load_settings().servers[0].port, 6697)

    def test_unusable_servers_are_dropped(self):
        write_settings(
            {"servers": [{"server": ""}, {"server": "has space"}, "nonsense", {"server": "irc.ok.net"}]}
        )
        self.assertEqual([s.server for s in load_settings().servers], ["irc.ok.net"])

    def test_empty_server_list_stays_empty(self):
        write_settings({"servers": []})
        self.assertEqual(load_settings().servers, ())

    def test_repeated_names_and_ids_are_made_unique(self):
        write_settings(
            {
                "servers": [
                    {"name": "Net", "server": "a.net", "id": "same"},
                    {"name": "net", "server": "b.net", "id": "same"},
                    {"name": "Net", "server": "c.net"},
                ]
            }
        )
        servers = load_settings().servers
        self.assertEqual([s.name for s in servers], ["Net", "net 2", "Net 3"])
        self.assertEqual(len({s.id for s in servers}), 3)

    def test_save_then_load_gives_the_same_settings(self):
        settings = load_settings()
        server = replace(settings.servers[0], password="secret")
        settings = replace(settings, quiet_mode=True, servers=(server,))
        self.assertTrue(save_settings(settings))
        self.assertEqual(load_settings(), settings)


class DefaultNameTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(default_name("irc.libera.chat"), "Libera")
        self.assertEqual(default_name("irc.oftc.net"), "Oftc")
        self.assertEqual(default_name("localhost"), "Localhost")
        self.assertEqual(default_name(""), "Server")


class ValidateProfileTests(unittest.TestCase):
    def fields(self, **changes):
        fields = {
            "name": "Libera",
            "server": "irc.libera.chat",
            "port": "6697",
            "nick": "Apple",
            "channels": "a, #b",
            "autoconnect": True,
            "account": "",
            "password": "",
        }
        fields.update(changes)
        return fields

    def test_good_profile(self):
        profile, problem, field = validate_profile(self.fields(), [])
        self.assertIsNone(problem)
        self.assertEqual(profile.port, 6697)
        self.assertEqual(profile.channels, "#a, #b")

    def test_problems_point_at_the_right_box(self):
        cases = [
            ({"name": " "}, "name"),
            ({"server": ""}, "server"),
            ({"server": "a b"}, "server"),
            ({"port": "abc"}, "port"),
            ({"port": "0"}, "port"),
            ({"port": "70000"}, "port"),
            ({"nick": ""}, "nick"),
            ({"nick": "a b"}, "nick"),
            ({"account": "a b"}, "account"),
            ({"password": "a\nb"}, "password"),
        ]
        for changes, expected in cases:
            profile, problem, field = validate_profile(self.fields(**changes), [])
            self.assertIsNone(profile, changes)
            self.assertEqual(field, expected, changes)

    def test_name_must_be_unique_ignoring_case(self):
        _, problem, field = validate_profile(self.fields(), ["LIBERA"])
        self.assertEqual(field, "name")


class LogTests(unittest.TestCase):
    def tearDown(self):
        setup_logging(Path(support.TEST_APPDATA) / "log-tests-done")  # let go of the test's log file

    def test_log_goes_to_the_test_folder(self):
        path = setup_logging()
        self.assertEqual(path, settings_path().parent / "connection.log")
        logging.getLogger("simple_irc.network.server_connection").info("[Libera] hello from the tests")
        text = path.read_text(encoding="utf-8")
        self.assertRegex(text.strip(), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[Libera\] hello from the tests$")

    def test_big_log_starts_again(self):
        folder = Path(support.TEST_APPDATA) / "rotating"
        path = setup_logging(folder)
        logger = logging.getLogger("simple_irc.test")
        for number in range(MAX_BYTES // 50 + 10):
            logger.info("line %05d %s", number, "x" * 30)
        self.assertTrue((folder / "connection.log.1").exists())
        self.assertLessEqual(path.stat().st_size, MAX_BYTES)


if __name__ == "__main__":
    unittest.main()
