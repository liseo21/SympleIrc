"""Accepting a server's own certificate (release 3.2): known_certificates.py,
open_stream's second try, the check after connecting, and /forgetcertificate."""

import asyncio
import os
import ssl
import tempfile
import unittest
from unittest import mock

import support
from support import make_connection

from simple_irc.network import known_certificates, server_connection
from simple_irc.network.connection_commands import CONNECT_ALLOWED

ONE, OTHER = b"certificate one", b"certificate two"


def refused(code):
    error = ssl.SSLCertVerificationError("certificate verify failed")
    error.verify_code = code
    return error


class TempAppData(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp(prefix="known-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": base}))


class RememberingTests(TempAppData):
    def test_first_same_changed_forgotten(self):
        status, seen = known_certificates.check("IRC.Small.Net", 6697, ONE)
        self.assertEqual(status, "new")
        self.assertEqual(len(seen), 95)
        self.assertEqual(known_certificates.check("irc.small.net", 6697, ONE), ("same", seen))
        self.assertEqual(known_certificates.check("irc.small.net", 6697, OTHER), ("changed", seen))
        self.assertEqual(known_certificates.check("irc.small.net", 6698, OTHER)[0], "new", "each port")
        self.assertTrue(known_certificates.forget("irc.small.net", 6697))
        self.assertFalse(known_certificates.forget("irc.small.net", 6697))
        self.assertEqual(known_certificates.check("irc.small.net", 6697, OTHER)[0], "new")

    def test_a_damaged_file_is_ignored(self):
        known_certificates.path().parent.mkdir(parents=True, exist_ok=True)
        known_certificates.path().write_text("nonsense\nirc.x:1 short\n", encoding="utf-8")
        self.assertEqual(known_certificates.load(), {})


class OpeningTests(unittest.TestCase):
    def opened(self, first_error, **kwargs):
        contexts = []

        async def fake_open(host, port, **options):
            contexts.append(options["ssl"])
            if len(contexts) == 1 and first_error:
                raise first_error
            return "r", "w"

        with mock.patch.object(server_connection.asyncio, "open_connection", fake_open):
            try:
                result = asyncio.run(server_connection.open_stream("irc.small.net", 6697, **kwargs))
            except ssl.SSLCertVerificationError:
                result = None
        return result, contexts

    def test_without_the_setting_it_is_refused(self):
        result, contexts = self.opened(refused(19))
        self.assertIsNone(result)
        self.assertEqual(len(contexts), 1)

    def test_with_the_setting_a_self_made_one_is_let_through(self):
        result, contexts = self.opened(refused(19), trust_own=True)
        self.assertEqual(result, ("r", "w"))
        self.assertEqual(contexts[0].verify_mode, ssl.CERT_REQUIRED, "checked first")
        self.assertEqual(contexts[1].verify_mode, ssl.CERT_NONE)

    def test_other_problems_are_still_refused(self):
        for code in (62, 10, 23):  # another name, expired, withdrawn
            with self.subTest(code):
                result, contexts = self.opened(refused(code), trust_own=True)
                self.assertIsNone(result)
                self.assertEqual(len(contexts), 1)

    def test_a_vouched_for_one_is_checked_as_always(self):
        result, contexts = self.opened(None, trust_own=True)
        self.assertEqual(len(contexts), 1)
        self.assertEqual(contexts[0].verify_mode, ssl.CERT_REQUIRED)


class CheckAfterConnectingTests(TempAppData):
    def writer(self, der, checked=False):
        secured = mock.Mock(spec=ssl.SSLObject)
        secured.context.check_hostname = checked
        secured.getpeercert.return_value = der
        writer = mock.Mock()
        writer.get_extra_info.return_value = secured
        return writer

    def test_remembered_then_refused_when_changed(self):
        conn = make_connection(server="irc.small.net", trust_own_certificate=True)
        self.assertEqual(conn.check_own_certificate(self.writer(ONE)), "")
        self.assertTrue(any("remembered" in t for t in conn.frame.texts()))
        self.assertEqual(conn.check_own_certificate(self.writer(ONE)), "")
        problem = conn.check_own_certificate(self.writer(OTHER))
        self.assertIn("not the one remembered", problem)
        self.assertIn("/forgetcertificate", problem)

    def test_a_checked_connection_is_left_alone(self):
        conn = make_connection(server="irc.small.net", trust_own_certificate=True)
        self.assertEqual(conn.check_own_certificate(self.writer(ONE, checked=True)), "")
        self.assertEqual(known_certificates.load(), {})

    def test_forgetting(self):
        conn = make_connection(server="irc.small.net", trust_own_certificate=True)
        conn.handle_command("forgetcertificate", "")
        self.assertIn("No certificate is remembered", conn.frame.last().text)
        conn.check_own_certificate(self.writer(ONE))
        conn.handle_command("forgetcertificate", "")
        self.assertIn("Forgot the certificate", conn.frame.last().text)
        self.assertEqual(conn.check_own_certificate(self.writer(OTHER)), "")

    def test_forgetting_needs_the_setting(self):
        conn = make_connection(server="irc.small.net")
        self.assertFalse(conn.profile.trust_own_certificate, "off at first")
        conn.handle_command("forgetcertificate", "")
        self.assertIn("does not accept its own certificate", conn.frame.last().text)

    def test_not_from_lines_sent_after_connecting(self):
        self.assertNotIn("forgetcertificate", CONNECT_ALLOWED)


if __name__ == "__main__":
    unittest.main()
