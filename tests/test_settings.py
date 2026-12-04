"""Loading, saving and checking settings (settings_store.py), and the
connection log (log.py)."""

import json
import logging
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import support

from simple_irc.settings import secret
from simple_irc.settings.log import MAX_BYTES, setup_logging
from simple_irc.settings.settings_store import (
    BROKEN_FILE,
    DEFAULT_PROFILE,
    default_name,
    load_settings,
    read_settings,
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
        settings_path().parent.mkdir(parents=True, exist_ok=True)  # whichever test runs first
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
        write_settings("{ this is not json")
        settings = load_settings()
        self.assertEqual([s.name for s in settings.servers], ["Libera"])


class DamagedFileTests(SettingsTestCase):
    # Bug 5 in the audit: a damaged file was silently replaced by the defaults,
    # and saving settings then lost your servers for good.

    def setUp(self):
        super().setUp()
        self.broken = settings_path().with_name(BROKEN_FILE)
        self.broken.unlink(missing_ok=True)

    def test_first_run_has_no_problem(self):
        self.assertEqual(read_settings()[1], "")
        self.assertFalse(self.broken.exists())

    def test_good_file_has_no_problem(self):
        write_settings({"servers": [{"server": "irc.oftc.net"}]})
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertEqual(settings.servers[0].server, "irc.oftc.net")
        self.assertFalse(self.broken.exists())

    def test_damaged_file_is_kept_and_you_are_told(self):
        damaged = '{"servers": [{"server": "irc.mine.net"}]'  # the closing } is missing
        write_settings(damaged)
        settings, problem = read_settings()
        self.assertEqual([s.name for s in settings.servers], ["Libera"])
        self.assertTrue(
            problem.startswith("Your settings file is damaged, so the default settings are in use.")
        )
        self.assertIn(BROKEN_FILE, problem)
        self.assertEqual(self.broken.read_text(encoding="utf-8"), damaged)

    def test_saving_afterwards_leaves_the_kept_copy(self):
        write_settings("[1, 2, 3]")  # JSON, but not settings
        settings, problem = read_settings()
        self.assertTrue(problem)
        save_settings(settings)
        self.assertEqual(self.broken.read_text(encoding="utf-8"), "[1, 2, 3]")

    def test_byte_order_mark_is_not_damage(self):
        # Notepad can put one at the start when you save the file yourself.
        settings_path().write_bytes(b"\xef\xbb\xbf" + json.dumps({"sounds": False}).encode())
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertFalse(settings.sounds)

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

    def test_saving_is_all_or_nothing(self):
        write_settings({"sounds": False})
        settings = load_settings()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            self.assertFalse(save_settings(replace(settings, sounds=True)))
        # The old file is untouched, whole and readable.
        kept, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertFalse(kept.sounds)
        self.assertTrue(save_settings(settings))
        leftovers = [p.name for p in settings_path().parent.iterdir() if p.name.endswith(".saving")]
        self.assertEqual(leftovers, [])  # the good save used the temporary file and moved it into place

    def test_ignore_list_is_saved_and_tidied(self):
        write_settings({"sounds": False})  # a file from before the setting existed
        self.assertEqual(load_settings().ignored, ())
        write_settings({"ignored": ["bob", "BOB", " eve ", "two words", 5, "", "Weird[x]", "weird{X}"]})
        self.assertEqual(load_settings().ignored, ("bob", "eve", "Weird[x]"))
        write_settings({"ignored": "bob"})  # not a list
        self.assertEqual(load_settings().ignored, ())
        self.assertTrue(save_settings(replace(load_settings(), ignored=("bob", "eve"))))
        self.assertEqual(load_settings().ignored, ("bob", "eve"))

    def test_quiet_own_is_off_unless_saved_on(self):
        write_settings({"sounds": False})  # a file from before the setting existed
        self.assertFalse(load_settings().quiet_own)
        self.assertTrue(save_settings(replace(load_settings(), quiet_own=True)))
        self.assertTrue(load_settings().quiet_own)

    def test_speak_own_is_off_unless_saved_on(self):
        write_settings({"sounds": False})  # a file from before the setting existed
        self.assertFalse(load_settings().speak_own)
        settings = replace(load_settings(), speak_own=True)
        self.assertTrue(save_settings(settings))
        self.assertTrue(load_settings().speak_own)

    def test_save_then_load_gives_the_same_settings(self):
        settings = load_settings()
        server = replace(settings.servers[0], password="secret")
        settings = replace(settings, quiet_mode=True, servers=(server,))
        self.assertTrue(save_settings(settings))
        self.assertEqual(load_settings(), settings)


class PasswordLockTests(SettingsTestCase):
    """Server passwords are locked by Windows in settings.json, never plain text."""

    def saved_server(self):
        return json.loads(settings_path().read_text(encoding="utf-8"))["servers"][0]

    def save_with_password(self, password="hunter2"):
        settings = load_settings()
        server = replace(settings.servers[0], password=password)
        settings = replace(settings, servers=(server,))
        self.assertTrue(save_settings(settings))
        return settings

    def test_saved_password_is_locked(self):
        settings = self.save_with_password("hunter2 \u00e9")
        saved = self.saved_server()
        self.assertNotIn("password", saved)
        self.assertTrue(saved["password_locked"].startswith(secret.PREFIX))
        self.assertNotIn("hunter2", settings_path().read_text(encoding="utf-8"))
        self.assertEqual(load_settings(), settings)

    def test_no_password_saves_nothing_to_lock(self):
        self.save_with_password("")
        saved = self.saved_server()
        self.assertNotIn("password", saved)
        self.assertNotIn("password_locked", saved)

    def test_plain_password_from_an_earlier_version_is_locked_on_loading(self):
        write_settings({"servers": [{"name": "Home", "server": "irc.example.org", "password": "old secret"}]})
        settings, problem = read_settings()
        self.assertEqual(problem, "")
        self.assertEqual(settings.servers[0].password, "old secret")
        saved = self.saved_server()
        self.assertNotIn("password", saved)
        self.assertIn("password_locked", saved)
        self.assertEqual(load_settings().servers[0].password, "old secret")

    def test_password_locked_elsewhere_is_dropped_and_you_are_told(self):
        # A locked value Windows will not unlock, as from another computer or account.
        write_settings(
            {"servers": [{"name": "Home", "server": "irc.example.org", "password_locked": "dpapi:AAAA"}]}
        )
        settings, problem = read_settings()
        self.assertEqual(settings.servers[0].password, "")
        self.assertIn("password for Home could not be unlocked", problem)

    def test_damaged_locked_value_is_not_used(self):
        for value in ("dpapi:not base64!", "plain words", 42):
            write_settings({"servers": [{"server": "irc.example.org", "password_locked": value}]})
            self.assertEqual(load_settings().servers[0].password, "")

    def test_if_windows_cannot_lock_it_signing_in_still_works(self):
        with mock.patch.object(secret, "lock", return_value=None):
            settings = self.save_with_password("hunter2")
        self.assertEqual(self.saved_server()["password"], "hunter2")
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
        assert profile is not None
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
        assert path is not None
        self.assertEqual(path, settings_path().parent / "connection.log")
        logging.getLogger("simple_irc.network.server_connection").info("[Libera] hello from the tests")
        last_line = path.read_text(encoding="utf-8").strip().splitlines()[-1]  # the log may hold older lines
        self.assertRegex(last_line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d \[Libera\] hello from the tests$")

    def test_big_log_starts_again(self):
        folder = Path(support.TEST_APPDATA) / "rotating"
        path = setup_logging(folder)
        assert path is not None
        logger = logging.getLogger("simple_irc.test")
        for number in range(MAX_BYTES // 50 + 10):
            logger.info("line %05d %s", number, "x" * 30)
        self.assertTrue((folder / "connection.log.1").exists())
        self.assertLessEqual(path.stat().st_size, MAX_BYTES)


if __name__ == "__main__":
    unittest.main()
