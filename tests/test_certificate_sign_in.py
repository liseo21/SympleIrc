"""Version 30: signing in with a certificate instead of a password (SASL
EXTERNAL), the certificate file in a server's settings, and /fingerprint.
The certificates used are throwaway ones in tests/certificates."""

import ssl
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from support import make_connection

from simple_irc.network import client_certificate
from simple_irc.network.server_connection import explain_connect_error
from simple_irc.settings.settings_store import ServerProfile, settings_from_data, validate_profile

CERTS = Path(__file__).resolve().parent / "certificates"
GOOD = str(CERTS / "test_certificate.pem")
CERT_ONLY = str(CERTS / "certificate_only.pem")
LOCKED = str(CERTS / "locked_key.pem")
MISSING = str(CERTS / "no_such_file.pem")


class CertificateFileTests(unittest.TestCase):
    def test_a_good_file(self):
        self.assertIsNone(client_certificate.check(GOOD))
        client_certificate.load_into(ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT), GOOD)

    def test_problems_in_plain_words(self):
        cases = {
            MISSING: "was not found.",
            CERT_ONLY: (
                "could not be used: it must hold both your certificate and its private key, in PEM form."
            ),
            LOCKED: "its private key is locked with a password. Use a key without one.",
        }
        for path, wanted in cases.items():
            problem = client_certificate.check(path)
            assert problem is not None
            self.assertTrue(problem.startswith("The certificate file "), path)
            self.assertTrue(problem.endswith(wanted), problem)

    def test_fingerprints_match_openssl(self):
        expected = (CERTS / "fingerprints.txt").read_text(encoding="ascii").split()
        prints = client_certificate.fingerprints(GOOD)
        self.assertEqual([prints["SHA-512"], prints["SHA-256"], prints["SHA-1"]], expected)
        self.assertEqual(client_certificate.fingerprints(CERT_ONLY), prints)
        self.assertEqual(client_certificate.fingerprints(MISSING), {})

    def test_a_file_that_cannot_be_used_is_explained_when_connecting(self):
        try:
            client_certificate.load_into(ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT), MISSING)
        except client_certificate.CertificateFileError as error:
            text = explain_connect_error(error, "irc.example.net", 6697)
        self.assertEqual(
            text,
            f"Could not connect to irc.example.net: the certificate file {MISSING} was not found. "
            "Check the certificate file in this server's settings.",
        )


class SettingsTests(unittest.TestCase):
    def boxes(self, **changes):
        return {"name": "Libera", "server": "irc.libera.chat", "port": "6697", "nick": "Apple", **changes}

    def test_checked_when_typed(self):
        profile, problem, field = validate_profile(self.boxes(certificate=f'  "{GOOD}" '), [])
        self.assertIsNone(problem)
        assert profile is not None
        self.assertEqual(profile.certificate, GOOD)  # quotes from "Copy as path" are taken off
        profile, problem, field = validate_profile(self.boxes(certificate=MISSING), [])
        self.assertIsNone(profile)
        self.assertEqual(field, "certificate")
        self.assertIn("was not found", str(problem))
        profile, _, _ = validate_profile(self.boxes(), [])
        assert profile is not None
        self.assertEqual(profile.certificate, "")

    def test_saved_and_read_back(self):
        settings = settings_from_data({"servers": [{"server": "irc.x", "certificate": " C:\\me.pem "}]})
        self.assertEqual(
            settings.servers[0].certificate, "C:\\me.pem"
        )  # a missing file is said when connecting
        settings = settings_from_data({"servers": [{"server": "irc.x", "certificate": 5}]})
        self.assertEqual(settings.servers[0].certificate, "")


class SignInTests(unittest.TestCase):
    def connect(self, password="", certificate=GOOD, offered="sasl=EXTERNAL,PLAIN"):
        conn = make_connection(password=password, certificate=certificate)
        conn.caps.start()
        self.assertEqual(conn.sent, ["CAP LS 302"])
        conn.handle_line(f":srv CAP * LS :multi-prefix {offered}")
        # multi-prefix is asked for on its own (capabilities.py); these tests are about signing in.
        conn.sent.remove("CAP REQ :multi-prefix")
        conn.handle_line(":srv CAP * ACK :multi-prefix")
        return conn

    def texts(self, conn):
        return conn.frame.texts()

    def test_signs_in_with_the_certificate(self):
        conn = self.connect()
        conn.handle_line(":srv CAP * ACK :sasl")
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line(":srv 903 Apple :SASL authentication successful")
        self.assertEqual(
            conn.sent, ["CAP LS 302", "CAP REQ :sasl", "AUTHENTICATE EXTERNAL", "AUTHENTICATE +", "CAP END"]
        )
        self.assertEqual(self.texts(conn), ["Signed in with your certificate."])

    def test_a_server_that_does_not_list_its_ways_is_tried(self):
        conn = self.connect(offered="sasl")
        conn.handle_line(":srv CAP * ACK :sasl")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE EXTERNAL")

    def test_falls_back_to_the_password(self):
        conn = self.connect(password="pw")
        conn.handle_line(":srv CAP * ACK :sasl")
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line(":srv 904 Apple :SASL authentication failed")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        conn.handle_line("AUTHENTICATE +")
        self.assertTrue(conn.sent[-1].startswith("AUTHENTICATE ") and conn.sent[-1] != "AUTHENTICATE +")
        conn.handle_line(":srv 903 Apple :SASL authentication successful")
        self.assertEqual(
            self.texts(conn),
            [
                "Your certificate was not accepted, so signing in with your password instead.",
                "Signed in as Apple.",
            ],
        )
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_the_password_is_used_when_the_server_does_not_take_certificates(self):
        conn = self.connect(password="pw", offered="sasl=PLAIN")
        conn.handle_line(":srv CAP * ACK :sasl")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")

    def test_a_certificate_alone_that_the_server_does_not_take(self):
        conn = self.connect(offered="sasl=PLAIN")
        self.assertEqual(
            self.texts(conn),
            ["This server does not accept signing in with a certificate, so carrying on without it."],
        )
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_a_refused_certificate_says_what_to_check(self):
        conn = self.connect()
        conn.handle_line(":srv CAP * ACK :sasl")
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line(":srv 904 Apple :SASL authentication failed")
        self.assertEqual(
            self.texts(conn),
            [
                "Could not sign in: SASL authentication failed. Your certificate may not be added to your "
                "account yet. Carrying on without signing in."
            ],
        )

    def test_nothing_changes_without_a_password_or_certificate(self):
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(":srv CAP * LS :sasl")
        self.assertEqual(conn.sent, ["CAP LS 302", "CAP END"], "asked what the server can do, but no sign in")


class FingerprintCommandTests(unittest.TestCase):
    def typed(self, certificate):
        from simple_irc.ui.typed_commands import TypedCommands

        frame = mock.Mock()
        frame.servers.active.name = "Libera"
        frame.servers.active.profile = replace(ServerProfile(), certificate=certificate)
        with mock.patch("simple_irc.ui.typed_commands.copy_to_clipboard", return_value=True) as copy:
            TypedCommands(frame).handle("/fingerprint")
        said = [c.args[0] for c in frame.add_message.call_args_list]
        return said, copy

    def test_lists_copies_and_explains(self):
        said, copy = self.typed(GOOD)
        expected = (CERTS / "fingerprints.txt").read_text(encoding="ascii").split()
        self.assertEqual(
            said[:3],
            [
                f"SHA-512 fingerprint: {expected[0]}",
                f"SHA-256 fingerprint: {expected[1]}",
                f"SHA-1 fingerprint: {expected[2]}",
            ],
        )
        copy.assert_called_once_with(expected[0])
        self.assertIn("The SHA-512 one is copied.", said[3])
        self.assertIn("/msg NickServ CERT ADD", said[3])

    def test_no_certificate(self):
        said, copy = self.typed("")
        self.assertEqual(
            said, ["Libera has no certificate file. Add one in its settings, with Control+comma."]
        )
        copy.assert_not_called()


class ServerWindowTests(unittest.TestCase):
    """The server window shows the certificate file and hands it back. No window is shown."""

    @classmethod
    def setUpClass(cls):
        import wx

        cls.app = wx.GetApp() or wx.App()

    def test_ok_keeps_the_certificate(self):
        import wx

        from simple_irc.ui.server_dialog import ServerDialog

        profile = ServerProfile(name="Libera", certificate=GOOD)
        dialog = ServerDialog(None, profile, [], "Edit server")  # pyright: ignore[reportArgumentType]
        try:
            self.assertEqual(dialog.certificate_box.GetValue(), GOOD)
            labels = " ".join(w.GetLabel() for w in dialog.GetChildren() if isinstance(w, wx.StaticText))
            self.assertIn("saved locked to your Windows account", labels)  # since version 23
            self.assertNotIn("plain text", labels)
            dialog.on_ok(wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_OK))
            assert dialog.result is not None
            self.assertEqual(dialog.result.certificate, GOOD)
        finally:
            dialog.Destroy()


if __name__ == "__main__":
    unittest.main()
