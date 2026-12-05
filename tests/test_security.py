"""Version 29: certificate problems in plain words, not answering CTCP when
you choose, and no chat text in the connection log."""

import logging
import ssl
import unittest
from dataclasses import replace
from unittest import mock

from support import FakeFrame, make_connection, registered

from simple_irc.network.server_connection import explain_connect_error, line_kind
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, settings_from_data
from test_connection import MODULE, ConnectionTestCase


def certificate_error(code, message=""):
    """The error Python raises when a certificate is refused, as it really looks."""
    error = ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed")
    error.verify_code = code
    error.verify_message = message
    return error


def ssl_error(reason):
    error = ssl.SSLError(1, f"[SSL: {reason}] something (_ssl.c:1147)")
    error.reason = reason
    return error


class ExplainTests(unittest.TestCase):
    def explain(self, error):
        return explain_connect_error(error, "irc.example.net", 6697)

    def test_certificate_problems(self):
        cases = {
            10: "its security certificate has expired",
            9: "is not valid yet. Check that your computer's date and time are right",
            18: "is self-signed, so nobody vouches",
            20: "not from an authority your computer trusts",
            62: "is for a different name. Check the address irc.example.net in settings",
        }
        for code, wanted in cases.items():
            text = self.explain(certificate_error(code))
            assert text is not None
            self.assertTrue(text.startswith("Could not connect to irc.example.net securely: "), code)
            self.assertIn(wanted, text)
            self.assertTrue(
                text.endswith("The connection was refused, to keep your password and messages safe.")
            )
            self.assertNotIn("SSL", text)

    def test_an_unknown_certificate_problem_still_says_what_it_can(self):
        text = self.explain(certificate_error(99, "something odd"))
        assert text is not None
        self.assertIn("could not be checked (something odd)", text)

    def test_a_port_that_is_not_secure(self):
        text = self.explain(ssl_error("WRONG_VERSION_NUMBER"))
        self.assertEqual(
            text,
            "Port 6697 on irc.example.net is not a secure port, so the program would not connect. "
            "Secure IRC is usually on port 6697. Check the port in settings.",
        )

    def test_other_errors_are_left_alone(self):
        self.assertIsNone(self.explain(ConnectionRefusedError("refused")))
        self.assertIsNone(self.explain(ssl_error("SOMETHING_ELSE")))


class RefusedCertificateTests(ConnectionTestCase):
    def test_spoken_in_plain_words_and_retried(self):
        async def refuse(host, port, certificate="", through=""):
            raise certificate_error(10, "certificate has expired")

        with mock.patch(f"{MODULE}.open_stream", refuse):
            conn = self.start()
            self.wait_for_text(
                "Could not connect to 127.0.0.1 securely: its security certificate has expired. "
                "The connection was refused, to keep your password and messages safe. "
                "Trying again in 5 seconds."
            )
        self.assertFalse(conn.connected)
        self.assertFalse(any("SSL" in t or t.startswith("Could not connect: ") for t in self.frame.texts()))
        self.assertTrue(self.frame.messages[-1].speak)


class CtcpSettingTests(unittest.TestCase):
    def test_on_by_default(self):
        conn = registered(make_connection())
        conn.handle_line(":bob!u@h PRIVMSG Apple :\x01VERSION\x01")
        self.assertEqual(len(conn.sent), 1)

    def test_off_answers_nothing(self):
        conn = registered(make_connection(FakeFrame(ctcp_replies=False)))
        for verb in ("VERSION", "TIME", "PING 123", "CLIENTINFO"):
            conn.handle_line(f":bob!u@h PRIVMSG Apple :\x01{verb}\x01")
        self.assertEqual(conn.sent, [])
        self.assertEqual(
            conn.frame.texts()[0], "bob asked for your client version. Not answered, as set in settings."
        )
        self.assertFalse(any(m.speak for m in conn.frame.messages))

    def test_saved_and_read_back(self):
        self.assertTrue(DEFAULT_SETTINGS.ctcp_replies)
        self.assertFalse(settings_from_data({"ctcp_replies": False}).ctcp_replies)
        self.assertTrue(
            settings_from_data({"ctcp_replies": "no"}).ctcp_replies
        )  # not a yes or no: the default
        self.assertEqual(replace(DEFAULT_SETTINGS, ctcp_replies=False).ctcp_replies, False)


class LogTests(unittest.TestCase):
    def test_line_kind(self):
        cases = {
            ":bob!u@h PRIVMSG #x :secret words": "PRIVMSG",
            "@time=x :srv 353 Apple = #x :a b": "353",
            "privmsg #x :hi": "PRIVMSG",
            ":bob!u@h": "unrecognised",
            "": "unrecognised",
            ":a \x01weird\x01 stuff": "unrecognised",
        }
        for line, kind in cases.items():
            self.assertEqual(line_kind(line), kind, line)

    def test_a_line_that_cannot_be_handled_is_logged_without_its_words(self):
        conn = registered(make_connection())
        with (
            mock.patch.object(conn.events, "handle", side_effect=ValueError("boom")),
            self.assertLogs("simple_irc.network.server_connection", logging.ERROR) as logs,
        ):
            conn.handle_line_safely(":bob!u@h PRIVMSG #x :my secret plans")
        logged = "\n".join(logs.output)
        self.assertIn("Problem handling a PRIVMSG line from the server (36 characters)", logged)
        self.assertNotIn("secret", logged)
        self.assertEqual(
            conn.frame.texts(), ["A line from the server could not be handled, so it was skipped."]
        )


if __name__ == "__main__":
    unittest.main()
