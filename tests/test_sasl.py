"""Signing in while connecting (sasl_login.py)."""

import base64
import unittest
from unittest import mock

import support
from support import make_connection


def started(password="hunter2", **changes):
    conn = make_connection(password=password, **changes)
    conn.start_login()
    return conn


class SaslTests(unittest.TestCase):
    def test_no_password_means_no_sign_in(self):
        conn = started(password="")
        self.assertEqual(conn.sent, [])
        self.assertEqual(conn.cap_state, "done")

    def test_full_sign_in(self):
        conn = started()
        self.assertEqual(conn.sent, ["CAP LS 302"])
        conn.handle_line(":srv CAP * LS :multi-prefix sasl=PLAIN,EXTERNAL")
        self.assertEqual(conn.sent[-1], "CAP REQ :sasl")
        conn.handle_line(":srv CAP * ACK :sasl")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE PLAIN")
        conn.handle_line("AUTHENTICATE +")
        expected = base64.b64encode(b"Apple\0Apple\0hunter2").decode("ascii")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE " + expected)
        conn.handle_line(":srv 903 Apple :SASL authentication successful")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertEqual(conn.cap_state, "done")
        self.assertIn("Signed in as Apple.", conn.frame.texts())

    def test_login_name_is_used_when_given(self):
        conn = started(account="realname")
        conn.handle_line(":srv CAP * LS :sasl")
        conn.handle_line(":srv CAP * ACK :sasl")
        conn.handle_line("AUTHENTICATE +")
        expected = base64.b64encode(b"realname\0realname\0hunter2").decode("ascii")
        self.assertEqual(conn.sent[-1], "AUTHENTICATE " + expected)

    def test_capability_list_in_two_parts(self):
        conn = started()
        conn.handle_line(":srv CAP * LS * :multi-prefix away-notify")
        self.assertEqual(conn.sent, ["CAP LS 302"])
        conn.handle_line(":srv CAP * LS :sasl")
        self.assertEqual(conn.sent[-1], "CAP REQ :sasl")

    def test_no_sasl_offered(self):
        conn = started()
        conn.handle_line(":srv CAP * LS :multi-prefix")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertIn("This server does not offer signing in, so carrying on without it.",
                      conn.frame.texts())

    def test_only_unsupported_mechanisms(self):
        conn = started()
        conn.handle_line(":srv CAP * LS :sasl=EXTERNAL")
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_refused(self):
        conn = started()
        conn.handle_line(":srv CAP * LS :sasl")
        conn.handle_line(":srv CAP * NAK :sasl")
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_wrong_password(self):
        conn = started()
        conn.handle_line(":srv CAP * LS :sasl")
        conn.handle_line(":srv CAP * ACK :sasl")
        conn.handle_line("AUTHENTICATE +")
        conn.handle_line(":srv 904 Apple :SASL authentication failed")
        self.assertEqual(conn.sent[-1], "CAP END")
        self.assertIn(
            "Could not sign in: SASL authentication failed. Carrying on without signing in.",
            conn.frame.texts(),
        )

    def test_old_server_without_cap(self):
        conn = started()
        conn.handle_line(":srv 421 Apple CAP :Unknown command")
        self.assertEqual(conn.cap_state, "done")

    def test_server_that_never_answers(self):
        conn = started()
        with mock.patch("simple_irc.network.sasl_login.time.time", return_value=conn.cap_started + 21):
            conn.check_login_timeout()
        self.assertEqual(conn.sent[-1], "CAP END")

    def test_password_never_appears_in_messages(self):
        conn = started(password="topsecret")
        for line in (":srv CAP * LS :sasl", ":srv CAP * ACK :sasl", "AUTHENTICATE +",
                     ":srv 903 Apple :ok"):
            conn.handle_line(line)
        self.assertFalse(any("topsecret" in text for text in conn.frame.texts()))

    def test_long_details_are_sent_in_pieces(self):
        # 400 is the most per line. A total that is an exact multiple of 400
        # needs an extra "AUTHENTICATE +" to say it is finished.
        for length, pieces, plus in ((10, 1, False), (288, 1, True), (500, 2, False)):
            conn = started(password="x" * length)
            conn.handle_line(":srv CAP * LS :sasl")
            conn.handle_line(":srv CAP * ACK :sasl")
            conn.sent.clear()
            conn.handle_line("AUTHENTICATE +")
            data = [line for line in conn.sent if line != "AUTHENTICATE +"]
            self.assertEqual(len(data), pieces, length)
            self.assertEqual(conn.sent[-1] == "AUTHENTICATE +", plus, length)
            self.assertTrue(all(len(line) <= len("AUTHENTICATE ") + 400 for line in data))


if __name__ == "__main__":
    unittest.main()
