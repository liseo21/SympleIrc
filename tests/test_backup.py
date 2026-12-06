"""Take your settings with you (release 2.10): settings/backup.py, /backup and
/restore, the Servers tab's buttons, and portable mode (settings/paths.py)."""

import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (finds the program)

from simple_irc.settings import backup, paths
from simple_irc.ui.settings_dialog import SettingsDialog
from test_window import WindowTestCase, settle

SETTINGS = {
    "speak_own": True,
    "servers": [{"id": "s1", "name": "Libera", "server": "irc.libera.chat", "password_locked": "LOCKED"}],
}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="backup-", dir=support.TEST_APPDATA))
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": str(self.folder)}))
        self.data = self.folder / "SimpleIRC"
        self.zip = self.folder / "backup.zip"


class BackupTests(FolderTestCase):
    def fill(self):
        write(self.data / "settings.json", json.dumps(SETTINGS))
        write(self.data / "spelling_words.txt", "teh\n")
        write(self.data / "sounds" / "mine" / "join.wav", "RIFF")
        write(self.data / "scripts" / "hi.mrc", "alias hi { echo hi }")
        write(self.data / "logs" / "Libera" / "#a.log", "a log")
        write(self.data / "connection.log", "not backed up")

    def test_round_trip(self):
        self.fill()
        self.assertEqual(backup.make_backup(self.zip, include_logs=False), 4)
        with zipfile.ZipFile(self.zip) as archive:
            names = set(archive.namelist())
            saved = json.loads(archive.read("settings.json"))
        self.assertEqual(
            names,
            {"about.txt", "settings.json", "spelling_words.txt", "sounds/mine/join.wav", "scripts/hi.mrc"},
        )
        self.assertNotIn("password_locked", saved["servers"][0], "passwords are left out")
        # Change things, then restore.
        write(self.data / "settings.json", json.dumps({**SETTINGS, "speak_own": False}))
        (self.data / "scripts" / "hi.mrc").unlink()
        count, problem = backup.restore_backup(self.zip)
        self.assertIsNone(problem)
        self.assertEqual(count, 4)
        restored = json.loads((self.data / "settings.json").read_text(encoding="utf-8"))
        self.assertTrue(restored["speak_own"])
        self.assertEqual(
            restored["servers"][0]["password_locked"], "LOCKED", "the password saved now is kept"
        )
        self.assertTrue((self.data / "scripts" / "hi.mrc").is_file())

    def test_logs_when_asked(self):
        self.fill()
        self.assertTrue(backup.has_logs())
        self.assertEqual(backup.make_backup(self.zip, include_logs=True), 5)
        with zipfile.ZipFile(self.zip) as archive:
            self.assertIn("logs/Libera/#a.log", archive.namelist())

    def test_nothing_saved_yet(self):
        with self.assertRaises(OSError):
            backup.make_backup(self.zip, include_logs=False)
        self.assertFalse(self.zip.exists())

    def bad_zip(self, *names):
        with zipfile.ZipFile(self.zip, "w") as archive:
            for name in names:
                archive.writestr(name, "x")
        return backup.check_backup(self.zip)[1] or ""

    def test_harmful_backups_refused(self):
        for names in (
            ("settings.json", "../evil.txt"),
            ("settings.json", "/evil.txt"),
            ("settings.json", "C:/evil.txt"),
            ("settings.json", "sounds/../../evil.txt"),
            ("settings.json", "program.exe"),
        ):
            with self.subTest(names=names):
                self.assertIn("never has", self.bad_zip(*names))
        self.assertIn("not a backup", self.bad_zip("readme.txt"))
        write(self.zip, "not a zip at all")
        self.assertIn("not a backup this program can read", backup.check_backup(self.zip)[1] or "")
        self.assertFalse((self.folder / "evil.txt").exists())

    def test_bad_settings_in_a_backup(self):
        write(self.data / "settings.json", json.dumps(SETTINGS))
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("settings.json", "{not json")
        count, problem = backup.restore_backup(self.zip)
        self.assertEqual((count, problem), (0, "The backup could not be restored completely."))
        self.assertEqual(json.loads((self.data / "settings.json").read_text(encoding="utf-8")), SETTINGS)


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.program = Path(tempfile.mkdtemp(prefix="program-", dir=support.TEST_APPDATA))

    def frozen(self):
        return (
            mock.patch.object(sys, "frozen", True, create=True),
            mock.patch.object(sys, "executable", str(self.program / "SimpleIRC.exe")),
        )

    def test_portable_txt_keeps_files_beside_the_program(self):
        frozen, executable = self.frozen()
        with frozen, executable:
            self.assertEqual(paths.data_folder(), Path(os.environ["APPDATA"]) / "SimpleIRC")
            (self.program / "portable.txt").write_text("")
            self.assertEqual(paths.data_folder(), self.program / "SimpleIRC-data")

    def test_never_from_the_source_code(self):
        self.assertIsNone(paths.program_folder())
        self.assertIsNone(paths.portable_folder())


class BackupWindowTests(WindowTestCase):
    def test_backup_and_restore_commands(self):
        data = Path(os.environ["APPDATA"]) / "SimpleIRC"
        write(data / "settings.json", json.dumps({"speak_own": True}))
        target = Path(os.environ["APPDATA"]) / "mine.zip"
        self.frame.commands.handle(f"/backup {target}")
        settle()
        self.assertTrue(target.is_file())
        self.assertIn("Saved passwords are not in it", " ".join(self.speaker.spoken))
        write(data / "settings.json", json.dumps({"speak_own": False}))
        self.assertFalse(self.frame.settings.speak_own)
        self.frame.commands.handle(f'/restore "{target}"')
        settle()
        self.assertIn("MessageBox: Restore", self.shown)
        self.assertTrue(self.frame.settings.speak_own, "the restored settings are in use")
        self.assertIn("Restored 3 files from the backup.", self.speaker.spoken)

    def test_restore_not_a_backup(self):
        target = Path(os.environ["APPDATA"]) / "nothing.zip"
        self.frame.commands.handle(f"/restore {target}")
        settle()
        self.assertNotIn("MessageBox: Restore", self.shown)
        self.assertIn("not a backup", " ".join(self.speaker.spoken))

    def test_the_restore_button(self):
        def press_restore(dialog):
            if isinstance(dialog, SettingsDialog):
                dialog.on_restore(None)
                return 0
            return 0

        with (
            mock.patch.object(self, "show_modal", side_effect=press_restore),
            mock.patch.object(self.frame.backups, "restore") as restore,
        ):
            self.frame.open_settings()
        restore.assert_called_once_with()
        self.assertEqual(self.saved, [], "the settings window's state was not saved")


if __name__ == "__main__":
    unittest.main()
