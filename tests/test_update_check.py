"""The update check (release 2.0): ui/update_check.py, /update and the Privacy tab,
with a pretend web address, so nothing is ever asked of the internet. Also the
installer script, installer.iss."""

import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import support

from simple_irc import app_info
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui import update_check
from simple_irc.ui.settings_dialog import SettingsDialog
from simple_irc.ui.update_check import is_newer, load_state, parse_version, save_state, state_file
from test_window import WindowTestCase, check_labels, settle

ADDRESS = "https://example.org/simpleirc-version.txt"
NOON = datetime(2026, 12, 6, 12, 0)
HERE = Path(__file__).resolve().parent.parent


class VersionTests(unittest.TestCase):
    def test_reading_a_version(self):
        self.assertEqual(parse_version("2.1\n"), (2, 1))
        self.assertEqual(parse_version(" 10.0.3 "), (10, 0, 3))
        for wrong in ("", "v2.1", "2.1 beta", "<html>", "2..1", "1.2.3.4.5", "99999"):
            self.assertIsNone(parse_version(wrong), wrong)

    def test_newer(self):
        self.assertTrue(is_newer((2, 1), (2, 0)))
        self.assertTrue(is_newer((2, 0, 1), (2, 0)))
        self.assertTrue(is_newer((10,), (9, 9)))
        self.assertFalse(is_newer((2, 0, 0), (2, 0)), "the same")
        self.assertFalse(is_newer((1, 11), (2, 0)))

    def test_only_https(self):
        with self.assertRaises(ValueError):
            update_check.fetch("http://example.org/version.txt")


class StateFileTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA)) / "update_check.txt"

    def test_kept_and_read(self):
        self.assertEqual(load_state(self.path), (None, ""), "no file yet")
        save_state(NOON, "2.1", self.path)
        self.assertEqual(load_state(self.path), (NOON, "2.1"))

    def test_nonsense_is_ignored(self):
        self.path.write_text("yesterday\nnot a version\n", encoding="utf-8")
        self.assertEqual(load_state(self.path), (None, ""))


class UpdateCommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        state_file().unlink(missing_ok=True)
        self.addCleanup(state_file().unlink, missing_ok=True)
        patcher = mock.patch.object(app_info, "UPDATE_ADDRESS", ADDRESS)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.answer = "2.0"
        self.asked = []
        self.time = NOON
        updates = self.frame.updates
        updates.fetch = self.fetch
        updates.run = lambda work: work()
        updates.now = lambda: self.time

    def fetch(self, address):
        self.asked.append(address)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def said(self):
        settle()
        return self.speaker.spoken[-1]

    def test_no_address(self):
        with mock.patch.object(app_info, "UPDATE_ADDRESS", ""):
            self.frame.commands.handle("/update")
        self.assertIn(update_check.NO_ADDRESS, self.said())
        self.assertEqual(self.asked, [])

    def test_already_newest(self):
        self.frame.commands.handle("/update")
        self.assertEqual(self.asked, [ADDRESS])
        self.assertIn(f"You have the newest version, {app_info.VERSION}.", self.said())

    def test_a_new_version(self):
        self.answer = "99.1\n"
        with mock.patch.object(app_info, "UPDATE_PAGE", "https://example.org/simpleirc"):
            self.frame.commands.handle("/update")
        self.assertIn(
            f"Version 99.1 of Simple IRC Client is out; you have {app_info.VERSION}. "
            "It is at https://example.org/simpleirc.",
            self.said(),
        )
        self.assertEqual(load_state(), (NOON, "99.1"))

    def test_cannot_ask(self):
        self.answer = OSError("no internet")
        self.frame.commands.handle("/update")
        self.assertIn("Could not check for a new version: no internet.", self.said())
        self.answer = "<html>"
        self.frame.commands.handle("/update")
        self.assertIn("Could not check for a new version: no version number.", self.said())

    def test_off_never_asks_by_itself(self):
        self.frame.updates.look()
        self.assertEqual(self.asked, [], "the checkbox is off at first")


class DailyCheckTests(WindowTestCase):
    settings_changes = {"check_updates": True}

    def setUp(self):
        super().setUp()
        state_file().unlink(missing_ok=True)
        self.addCleanup(state_file().unlink, missing_ok=True)
        patcher = mock.patch.object(app_info, "UPDATE_ADDRESS", ADDRESS)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.answer = "99.1"
        self.asked = 0
        self.time = NOON
        updates = self.frame.updates
        updates.fetch = self.fetch
        updates.run = lambda work: work()
        updates.now = lambda: self.time

    def fetch(self, address):
        self.asked += 1
        return self.answer

    def lines(self):
        settle()
        return [line for line in self.speaker.spoken if "is out" in line]

    def test_once_a_day_and_once_each_version(self):
        self.frame.updates.look()
        self.assertEqual(self.asked, 1)
        self.assertEqual(len(self.lines()), 1)
        self.time = NOON + timedelta(hours=5)
        self.frame.updates.look()
        self.assertEqual(self.asked, 1, "not again the same day")
        self.time = NOON + timedelta(days=1)
        self.frame.updates.look()
        self.assertEqual(self.asked, 2)
        self.assertEqual(len(self.lines()), 1, "the same new version is said only once")
        self.answer = "99.4"
        self.time = NOON + timedelta(days=2)
        self.frame.updates.look()
        self.assertEqual(len(self.lines()), 2, "a newer one is said")

    def test_quiet_when_it_cannot_ask(self):
        self.answer = "nonsense"
        self.frame.updates.look()
        self.assertEqual(self.lines(), [])
        self.assertFalse(any("Could not" in line for line in self.speaker.spoken))
        self.answer = "99.1"
        self.time = NOON + timedelta(hours=1)
        self.frame.updates.look()
        self.assertEqual(self.lines(), [], "an answer it could not read still counts as asking that day")


class PrivacyTabTests(unittest.TestCase):
    def open(self, settings):
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        return dialog

    def test_hidden_without_an_address(self):
        with mock.patch.object(app_info, "UPDATE_ADDRESS", ""):
            dialog = self.open(replace(DEFAULT_SETTINGS, check_updates=True))
        self.assertIsNone(dialog.updates_box)
        self.assertTrue(dialog.get_settings().check_updates, "kept, not reset")

    def test_shown_with_an_address(self):
        with mock.patch.object(app_info, "UPDATE_ADDRESS", ADDRESS):
            dialog = self.open(DEFAULT_SETTINGS)
        box = dialog.updates_box
        assert box is not None
        self.assertFalse(box.GetValue(), "off at first")
        self.assertEqual(box.GetLabel(), "Tell me when a &new version is out (asks once a day)")
        check_labels(self, dialog)
        box.SetValue(True)
        self.assertTrue(dialog.get_settings().check_updates)


class GitHubAddressTests(unittest.TestCase):
    """Release 3.1: the update check asks the newest GitHub release."""

    def test_the_address_is_the_newest_release(self):
        self.assertTrue(app_info.UPDATE_ADDRESS.startswith("https://github.com/"))
        self.assertTrue(app_info.UPDATE_ADDRESS.endswith("/releases/latest/download/latest-version.txt"))
        self.assertTrue(app_info.UPDATE_PAGE.startswith("https://github.com/"))
        self.assertIn(app_info.UPDATE_PAGE, update_check.describe_new("9.9"))

    def test_the_build_writes_the_version_file(self):
        import build_exe

        folder = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA))
        path = build_exe.write_latest_version(folder)
        self.assertEqual(path.name, "latest-version.txt")
        text = path.read_text(encoding="utf-8")
        self.assertEqual(parse_version(text), parse_version(app_info.VERSION))
        self.assertLessEqual(len(text.encode()), update_check.MAX_ANSWER)


class InstallerScriptTests(unittest.TestCase):
    def setUp(self):
        self.script = (HERE / "installer.iss").read_text(encoding="utf-8")

    def test_every_document_is_installed(self):
        import build_exe

        for name in (*build_exe.DOCUMENTS, "SimpleIRC.exe"):
            self.assertIn(f'Source: "{{#SourceDir}}\\{name}"', self.script, name)
        self.assertIn('Source: "{#SourceDir}\\licenses\\*"', self.script)

    def test_settings_are_kept_unless_you_say(self):
        self.assertIn("MB_YESNO or MB_DEFBUTTON2", self.script, "No is the answer at first")
        self.assertIn("not UninstallSilent", self.script)
        self.assertIn("{userappdata}\\SimpleIRC", self.script)

    def test_desktop_shortcut_only_if_ticked(self):
        self.assertIn(
            'Name: "desktopicon"; Description: "Put a shortcut on the &desktop"; Flags: unchecked',
            self.script,
        )


if __name__ == "__main__":
    unittest.main()
