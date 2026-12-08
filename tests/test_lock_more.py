"""Release 3.3: locking commands sent after connecting and channel passwords
(settings_store.lock_more), /servercertificate, and the release's checksums file."""

import hashlib
import json
import ssl
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import support
from support import make_connection

from simple_irc.network import known_certificates
from simple_irc.settings import backup, secret
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    load_settings,
    read_settings,
    save_settings,
    settings_path,
)

COMMANDS = "/msg NickServ identify hunter2\n/join #more"
CHANNELS = "#linux, #secret swordfish"


class LockMoreTests(unittest.TestCase):
    def setUp(self):
        settings_path().parent.mkdir(parents=True, exist_ok=True)
        settings_path().unlink(missing_ok=True)

    def save(self, lock_more):
        settings = load_settings()
        server = replace(settings.servers[0], connect_commands=COMMANDS, channels=CHANNELS)
        settings = replace(settings, servers=(server,), lock_more=lock_more)
        self.assertTrue(save_settings(settings))
        return settings, settings_path().read_text(encoding="utf-8")

    def test_off_at_first_and_saved_as_before(self):
        self.assertFalse(DEFAULT_SETTINGS.lock_more)
        settings, text = self.save(False)
        self.assertIn("hunter2", text)
        self.assertIn("swordfish", text)
        self.assertNotIn('_locked": "dpapi', text.replace("password_locked", ""))
        self.assertEqual(load_settings(), settings)

    def test_on_locks_them_and_they_load_back(self):
        settings, text = self.save(True)
        self.assertNotIn("hunter2", text)
        self.assertNotIn("swordfish", text)
        saved = json.loads(text)["servers"][0]
        self.assertTrue(saved["connect_commands_locked"].startswith(secret.PREFIX))
        self.assertEqual(saved["connect_commands"], "")
        self.assertEqual(saved["channels"], "#linux, #secret", "the names stay readable")
        self.assertEqual(load_settings(), settings)

    def test_channels_without_passwords_stay_plain(self):
        settings = load_settings()
        server = replace(settings.servers[0], channels="#linux, #python")
        self.assertTrue(save_settings(replace(settings, servers=(server,), lock_more=True)))
        saved = json.loads(settings_path().read_text(encoding="utf-8"))["servers"][0]
        self.assertNotIn("channels_locked", saved)
        self.assertEqual(saved["channels"], "#linux, #python")

    def test_turning_it_off_saves_them_plain_again(self):
        settings, _text = self.save(True)
        self.assertTrue(save_settings(replace(load_settings(), lock_more=False)))
        text = settings_path().read_text(encoding="utf-8")
        self.assertIn("hunter2", text)
        self.assertNotIn("connect_commands_locked", text)

    def test_locked_elsewhere_falls_back_and_you_are_told(self):
        self.save(True)
        with mock.patch.object(secret, "unlock", return_value=None):
            settings, problem = read_settings()
        server = settings.servers[0]
        self.assertEqual(server.connect_commands, "")
        self.assertEqual(server.channels, "#linux, #secret", "the names without passwords")
        self.assertIn("could not be unlocked", problem)

    def test_windows_cannot_lock_so_kept_as_it_is(self):
        with mock.patch.object(secret, "lock", return_value=None):
            settings, text = self.save(True)
        self.assertIn("hunter2", text)
        self.assertEqual(load_settings(), settings)

    def test_a_backup_leaves_them_out(self):
        _settings, text = self.save(True)
        servers = json.loads(backup.without_passwords(text))["servers"]
        self.assertNotIn("connect_commands_locked", servers[0])
        self.assertNotIn("channels_locked", servers[0])
        self.assertEqual(servers[0]["channels"], "#linux, #secret")


class ServerCertificateTests(unittest.TestCase):
    def connected(self, der, checked):
        conn = make_connection(name="Small")
        secured = mock.Mock(spec=ssl.SSLObject)
        secured.context.check_hostname = checked
        secured.getpeercert.return_value = der
        conn.writer = mock.Mock()
        conn.writer.get_extra_info.return_value = secured
        return conn

    def test_vouched_for(self):
        conn = self.connected(b"one", checked=True)
        conn.handle_command("servercertificate", "")
        said = conn.frame.last().text
        self.assertIn(known_certificates.fingerprint(b"one"), said)
        self.assertIn("An authority your computer trusts vouches for it", said)

    def test_own_certificate(self):
        conn = self.connected(b"one", checked=False)
        conn.handle_command("servercertificate", "")
        self.assertIn("No authority vouches for it", conn.frame.last().text)

    def test_not_connected(self):
        conn = make_connection(name="Small")
        conn.handle_command("servercertificate", "")
        self.assertIn("Not connected to Small", conn.frame.last().text)


class ChecksumTests(unittest.TestCase):
    def test_the_build_writes_checksums(self):
        import build_exe

        folder = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA))
        files = [folder / "a.zip", folder / "b-setup.exe"]
        for number, file in enumerate(files):
            file.write_bytes(bytes([number]) * 10)
        path = build_exe.write_checksums(files)
        self.assertEqual(path.name, f"SimpleIRC-{build_exe.VERSION}-checksums.txt")
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], hashlib.sha256(bytes([0]) * 10).hexdigest().upper() + "  a.zip")
        self.assertTrue(lines[1].endswith("  b-setup.exe"))


if __name__ == "__main__":
    unittest.main()
