"""The release security check (version 40): each guard the program relies on
to keep you safe, tested so it cannot quietly stop working. Other guards have
their own tests: test_robustness.py (nothing sent is more than one line, junk
from the network), test_links.py (only web pages open, lookalike addresses),
test_settings.py (passwords locked), test_privacy.py (proxies, scripts asking
before raw lines) and test_security.py (certificates, CTCP replies)."""

import asyncio
import base64
import inspect
import json
import logging
import os
import re
import ssl
import tempfile
import unittest
from unittest import mock

import support
from support import make_connection, registered

from simple_irc.network import server_connection
from simple_irc.scripting.mirc_commands import ScriptCommands
from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.settings.chat_logs import log_path, safe_name
from test_scripts import FakeHost


class Captured(logging.Handler):
    """Everything the program writes to its connection log."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


class LogTestCase(unittest.TestCase):
    def setUp(self):
        self.log = Captured()
        logger = logging.getLogger("simple_irc")
        logger.addHandler(self.log)
        level = logger.level
        logger.setLevel(logging.DEBUG)
        self.addCleanup(logger.setLevel, level)
        self.addCleanup(logger.removeHandler, self.log)


class PasswordTests(LogTestCase):
    """Your password goes to your server, inside the sign-in, and nowhere else:
    not the connection log, not the window, not speech."""

    PASSWORD = "hunter2-secret"

    def hidden(self, conn):
        locked = base64.b64encode(f"Apple\0Apple\0{self.PASSWORD}".encode()).decode()
        for place, lines in (("the connection log", self.log.lines), ("the window", conn.frame.texts())):
            for line in lines:
                with self.subTest(place=place, line=line):
                    self.assertNotIn(self.PASSWORD, line)
                    self.assertNotIn(locked, line)

    def test_signing_in(self):
        conn = make_connection(password=self.PASSWORD)
        conn.caps.start()
        for line in (
            ":srv CAP * LS :sasl=PLAIN",
            ":srv CAP * ACK :sasl",
            "AUTHENTICATE +",
            ":srv 903 Apple :SASL authentication successful",
            ":srv 001 Apple :Welcome",
        ):
            conn.handle_line(line)
        sent = [line for line in conn.sent if line.startswith("AUTHENTICATE ") and len(line) > 20]
        self.assertEqual(len(sent), 1, "the password went to the server, once")
        self.hidden(conn)

    def test_a_wrong_password(self):
        conn = make_connection(password=self.PASSWORD)
        conn.caps.start()
        for line in (
            ":srv CAP * LS :sasl",
            ":srv CAP * ACK :sasl",
            "AUTHENTICATE +",
            f":srv 904 Apple :SASL authentication failed {self.PASSWORD}",  # even if a server repeats it
        ):
            conn.handle_line(line)
        self.assertNotIn(self.PASSWORD, "\n".join(self.log.lines))

    def test_a_line_that_breaks_something_is_logged_without_its_words(self):
        conn = registered(make_connection(password=self.PASSWORD))
        with mock.patch.object(conn, "handle_line", side_effect=ValueError("boom")):
            conn.handle_line_safely(f":bob!u@h PRIVMSG Apple :{self.PASSWORD}")
        self.assertTrue(self.log.lines)
        self.assertNotIn(self.PASSWORD, "\n".join(self.log.lines))

    def test_services_are_never_in_chat_logs(self):
        conn = registered(make_connection())
        conn.frame.settings = conn.frame.settings.__class__(chat_logs=True)
        with mock.patch.object(server_connection.chat_logs, "write") as write:
            conn.log_chat("NickServ", f"identify {self.PASSWORD}")
            conn.log_chat("ChanServ", "op #test")
            write.assert_not_called()
            conn.log_chat("bob", "hello")
            write.assert_called_once()


class SecureConnectionTests(unittest.TestCase):
    """Every connection is secure, and the server must prove who it is."""

    def opened_with(self, **kwargs):
        seen = {}

        async def fake_open(host, port, **options):
            seen.update(options, host=host)
            return None, None

        with mock.patch.object(server_connection.asyncio, "open_connection", fake_open):
            asyncio.run(server_connection.open_stream("irc.example.net", 6697, **kwargs))
        return seen

    def test_the_certificate_is_checked(self):
        seen = self.opened_with()
        context = seen["ssl"]
        self.assertIsInstance(context, ssl.SSLContext)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertEqual(seen["server_hostname"], "irc.example.net")
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_there_is_no_way_to_turn_checking_off(self):
        # Release 3.2: only open_stream may skip the check, and only for a server with
        # "Accept this server's own certificate" ticked (test_known_certificates.py).
        whole = inspect.getsource(server_connection)
        opener = inspect.getsource(server_connection.open_stream)
        for weakening in ("CERT_NONE", "check_hostname = False", "_create_unverified_context", "ssl=False"):
            with self.subTest(weakening):
                self.assertNotIn(weakening, whole.replace(opener, ""))
                self.assertNotIn("_create_unverified_context", opener)
                self.assertNotIn("ssl=False", opener)
        checked_first = opener.index("if not trust_own or error.verify_code not in OWN_CERTIFICATE")
        self.assertLess(checked_first, opener.index("CERT_NONE"), "the checked way is always tried first")


class ScriptPowerTests(unittest.TestCase):
    """What a script can make the program do. Scripts can run their own
    commands only, never the program's own: so a script cannot change your keys
    or settings, or allow itself to send raw lines."""

    def test_scripts_cannot_reach_the_program_commands(self):
        folder = tempfile.mkdtemp(prefix="scripts-", dir=support.TEST_APPDATA)
        commands = set(ScriptCommands(ScriptEngine(FakeHost(), folder)).table)
        for name in ("bind", "unbind", "keys", "settings", "scriptraw", "speech", "speakown", "logs", "load"):
            with self.subTest(name):
                self.assertNotIn(name, commands)

    def test_only_join_part_nick_and_ctcp_go_through_the_typed_commands(self):
        # /ctcp (version 1.1) sends one checked request to one person; DCC is refused.
        source = inspect.getsource(ScriptCommands)
        passed = re.findall(r'client_command\("(/\w+) ', source)
        self.assertEqual(sorted(passed), ["/ctcp", "/join", "/nick", "/part"])

    def test_raw_lines_always_go_through_the_question(self):
        # A script's own /raw asks first (raw_line). Its other commands send a line
        # straight away, but each starts with a fixed command, so the script cannot
        # choose what kind of line it is.
        source = inspect.getsource(ScriptCommands)
        calls = re.findall(r"host\.raw\((f?\"[^\"]*)", source)
        self.assertEqual(len(calls), source.count("host.raw("), "a raw line not starting with fixed text")
        firsts = sorted(call.lstrip("f").strip('"').split(" ")[0] for call in calls)
        self.assertEqual(firsts, ["INVITE", "KICK", "MODE", "TOPIC", "WHOIS"])


class DamagedVariablesTests(LogTestCase):
    def test_the_log_does_not_say_what_was_in_it(self):
        folder = tempfile.mkdtemp(prefix="scripts-", dir=support.TEST_APPDATA)
        path = os.path.join(folder, "vars.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(["my-private-note"], handle)
        ScriptEngine(FakeHost(), folder, path)
        self.assertTrue(any("damaged" in line for line in self.log.lines))
        self.assertNotIn("my-private-note", "\n".join(self.log.lines))


class LogFileNameTests(unittest.TestCase):
    """Channel and server names come from other people, so they can never pick
    where a chat log is written."""

    def test_names_cannot_leave_the_logs_folder(self):
        from datetime import datetime

        from simple_irc.settings.chat_logs import logs_folder

        when = datetime(2026, 12, 5)
        for server, place in (
            ("..", "#test"),
            ("Local", ".."),
            ("..\\..\\Windows", "#a"),
            ("Local", "#..\\..\\..\\evil"),
            ("Local", "#a/../../b"),
            ("C:", "#test"),
            ("Local", "\\\\server\\share"),
        ):
            with self.subTest(server=server, place=place):
                path = log_path(server, place, when).resolve()
                self.assertEqual(path.parent.parent, logs_folder().resolve())

    def test_names_windows_would_refuse(self):
        for name, safe in (
            ("CON", "_CON"),
            ("nul.txt", "_nul.txt"),
            ("", "_"),
            ("...", "_"),
            ("a\0b", "a_b"),
        ):
            with self.subTest(name):
                self.assertEqual(safe_name(name), safe)


class DependencyTests(unittest.TestCase):
    """The libraries the program needs are pinned to the versions tested with
    NVDA (pyproject.toml), and what is installed is within them."""

    def test_pinned_and_installed(self):
        import pathlib
        import tomllib
        from importlib.metadata import version

        project = pathlib.Path(support.SRC).parent / "pyproject.toml"
        needed = tomllib.loads(project.read_text(encoding="utf-8"))["project"]["dependencies"]
        self.assertEqual(len(needed), 2)
        for requirement in needed:
            name, _, pinned = requirement.partition("~=")
            with self.subTest(name):
                self.assertTrue(pinned, f"{requirement} is not pinned")
                wanted = [int(part) for part in pinned.split(".")]
                installed = [int(re.match(r"\d+", part).group()) for part in version(name).split(".")[:3]]  # pyright: ignore[reportOptionalMemberAccess]
                self.assertEqual(installed[:2], wanted[:2], "a different feature version")
                self.assertGreaterEqual(installed, wanted)


if __name__ == "__main__":
    unittest.main()
