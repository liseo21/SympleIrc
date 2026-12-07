"""Signing in without sending your password (release 3.2): scram.py, and its
place in signing in (sasl_login.py). The numbers are RFC 7677's own example."""

import base64
import unittest
from unittest import mock

from support import make_connection

from simple_irc.network import scram
from simple_irc.network.scram import ScramClient, ScramError

NONCE = "rOprNGfwEbeRWgbNEkqO"
SERVER_FIRST = f"r={NONCE}%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096"
CLIENT_FINAL = (
    f"c=biws,r={NONCE}%hvYDpWUa2RaTCAfuxFIlj)hNlF$k0,p=dHzbZapWIk4jUhN+Ute9ytag9zjfMHgsqmmiz7AndVQ="
)
SERVER_FINAL = "v=6rriTRBi23WpRR/wtup+mMhUZUn/dB5nLTJRsjl95G4="


def encoded(text):
    return base64.b64encode(text.encode()).decode("ascii")


def decoded(line):
    return base64.b64decode(line.split(" ", 1)[1]).decode()


class ScramClientTests(unittest.TestCase):
    def test_the_rfc_example(self):
        client = ScramClient("SCRAM-SHA-256", "user", "pencil", NONCE)
        self.assertEqual(client.first(), f"n,,n=user,r={NONCE}")
        self.assertEqual(client.final(SERVER_FIRST), CLIENT_FINAL)
        client.check(SERVER_FINAL)

    def test_a_server_that_does_not_know_the_password(self):
        client = ScramClient("SCRAM-SHA-256", "user", "pencil", NONCE)
        client.final(SERVER_FIRST)
        for wrong in ("v=" + encoded("nonsense"), "e=invalid-proof", "", "v=***"):
            with self.subTest(wrong), self.assertRaises(ScramError):
                client.check(wrong)

    def test_answers_that_cannot_be_right(self):
        for server_first in (
            "r=someoneelse,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096",  # not our number
            f"r={NONCE},s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096",  # nothing of the server's added
            f"r={NONCE}x,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=100",  # too few rounds
            f"r={NONCE}x,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=99999999",  # too many: would freeze
            f"r={NONCE}x,s=,i=4096",
            f"r={NONCE}x,s=!!,i=4096",
            f"m=ext,r={NONCE}x,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=4096",
        ):
            with self.subTest(server_first), self.assertRaises(ScramError):
                ScramClient("SCRAM-SHA-256", "user", "pencil", NONCE).final(server_first)

    def test_names_with_commas(self):
        self.assertEqual(scram.escape_name("a=b,c"), "a=3Db=2Cc")


class SignInTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(scram.secrets, "token_urlsafe", return_value=NONCE))

    def started(self, offered="sasl=SCRAM-SHA-256,PLAIN", scram_on=True):
        conn = make_connection(password="pencil", account="user", scram=scram_on)
        conn.caps.start()
        conn.handle_line(f":srv CAP * LS :{offered}")
        conn.handle_line(":srv CAP * ACK :sasl")
        return conn

    def test_signing_in_without_sending_the_password(self):
        conn = self.started()
        self.assertEqual(conn.sent[-1], "AUTHENTICATE SCRAM-SHA-256")
        conn.handle_line("AUTHENTICATE +")
        self.assertEqual(decoded(conn.sent[-1]), f"n,,n=user,r={NONCE}")
        conn.handle_line("AUTHENTICATE " + encoded(SERVER_FIRST))
        self.assertEqual(decoded(conn.sent[-1]), CLIENT_FINAL)
        conn.handle_line("AUTHENTICATE " + encoded(SERVER_FINAL))
        self.assertEqual(conn.sent[-1], "AUTHENTICATE +")
        conn.handle_line(":srv 903 user :SASL authentication successful")
        self.assertIn("Signed in as user, without sending your password.", conn.frame.texts())
        self.assertTrue(conn.sign_in.signed_in)
        for line in conn.sent:
            self.assertNotIn(encoded("pencil")[:6], line)
            self.assertNotIn("pencil", line)

    def test_a_server_that_cannot_prove_it_is_stopped(self):
        conn = self.started()
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line("AUTHENTICATE " + encoded(SERVER_FIRST))
        conn.handle_line("AUTHENTICATE " + encoded("v=" + encoded("not the right one")))
        self.assertIn("AUTHENTICATE *", conn.sent)
        self.assertNotIn("AUTHENTICATE PLAIN", conn.sent, "the password is not sent some other way")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertTrue(any("could not prove it knows your password" in t for t in conn.frame.texts()))
        self.assertFalse(conn.sign_in.signed_in)

    def test_too_few_rounds_is_stopped(self):
        conn = self.started()
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line("AUTHENTICATE " + encoded(f"r={NONCE}x,s=W22ZaJ0SNY7soEsUEjb6gQ==,i=10"))
        self.assertIn("AUTHENTICATE *", conn.sent)
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_not_accepted_falls_back_to_the_usual_way(self):
        conn = self.started()
        conn.handle_line(":srv 904 user :SASL authentication failed")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        self.assertTrue(any("did not work on this server" in t for t in conn.frame.texts()))

    def test_sha512_first_and_only_one_scram_tried(self):
        conn = self.started("sasl=SCRAM-SHA-256,SCRAM-SHA-512,PLAIN")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE SCRAM-SHA-512")
        conn.handle_line(":srv 904 user :SASL authentication failed")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")

    def test_a_server_without_scram_is_said(self):
        conn = self.started("sasl=PLAIN")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        self.assertTrue(any("does not offer signing in without sending" in t for t in conn.frame.texts()))

    def test_off_at_first_and_off_means_plain(self):
        self.assertFalse(make_connection().profile.scram)
        conn = self.started(scram_on=False)
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        self.assertFalse(any("SCRAM" in t for t in conn.frame.texts()))


if __name__ == "__main__":
    unittest.main()
