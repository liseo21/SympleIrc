"""Awkward and hostile input, thrown at everything that reads outside data:
lines from the server, the commands you type, scripts and the settings file.

These used to be one-off audits. Now they run with every check. Nothing may
raise, and nothing may write an error to the log. Every piece is tried in
turn, so a new event, command or script function is covered automatically.
The random parts use fixed seeds, so a failure happens again the same way;
the failure message shows the input that caused it."""

import logging
import os
import random
import tempfile
import traceback
import unittest
from dataclasses import fields
from unittest import mock

import support
from support import FakeFrame, make_connection, make_profile, registered

from simple_irc.network import server_connection
from simple_irc.network.connection_commands import CONNECTION_COMMANDS
from simple_irc.network.irc_events import EventHandler
from simple_irc.network.server_connection import ServerConnection
from simple_irc.scripting.mirc_commands import ScriptCommands
from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.scripting.mirc_functions import FUNCTIONS
from simple_irc.settings.settings_store import DEFAULT_SETTINGS, ServerProfile, settings_from_data
from test_scripts import FakeHost

# Words that have caused trouble somewhere: empty, separators, control codes,
# CTCP, colours, right-to-left marks, emoji, half a character, very long.
WEIRD = [
    "",
    " ",
    ":",
    "::",
    "#",
    "#test",
    "##",
    "&x",
    "Apple",
    "apple",
    "APPLE",
    "bob",
    "*",
    "@",
    "+",
    "\x01",
    "\x01ACTION",
    "\x01VERSION\x01",
    "\x01PING 1\x01",
    "\x01ACTION waves\x01",
    "\x01\x01",
    "\x02bold\x0f",
    "\x0304,12c",
    "\x03",
    "\x0399,99",
    "‮",
    "​",
    "é",
    "\U0001f600",
    "\ud800",
    "a" * 600,
    "http://x",
    "https://xn--e1afmkfd.xn--p1ai/",
    "http://exаmple.com",
    "www.",
    "-1",
    "0",
    "99999999999999999999",
    "=",
    "a,b,c",
    ",",
    "#a,#b",
    "key",
    "\t",
    "\x00",
    "\r",
]
PREFIXES = [
    "",
    ":irc.example.net ",
    ":bob!u@h ",
    ":Apple!u@h ",
    ":apple!x@y ",
    ":bob ",
    ":! ",
    ":!@ ",
    ":a.b!c@d ",
    ":" + "n" * 300 + "!u@h ",
    "@tag=1 :bob!u@h ",
    "@ ",
    ":",
]
# Arguments for typed commands and script commands, from nothing to too much.
ARGUMENTS = [
    "",
    " ",
    "#test",
    "bob",
    "bob hello there",
    "#test bob reason",
    "#a,#b key1,key2",
    "+o bob",
    "-",
    "*",
    ":",
    "\x01ACTION x\x01",
    "\U0001f600 ‮",
    "a" * 600,
    "\ud800",
    "\x00",
    "#",
    "0",
    "-1",
]


class ErrorLog(logging.Handler):
    """Catches anything written to the log as an error while it is attached."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.records: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(self.format(record))


class RobustTestCase(unittest.TestCase):
    """Collects every problem, then fails once with a short list, so one bug
    does not hide the next and the output stays readable."""

    def setUp(self):
        self.problems: dict[str, str] = {}
        self.log = ErrorLog()
        logging.getLogger().addHandler(self.log)
        self.addCleanup(logging.getLogger().removeHandler, self.log)

    def attempt(self, what, function, *args):
        """Run function(*args). Note it if it raises, or if it logs an error."""
        logged_before = len(self.log.records)
        try:
            function(*args)
        except Exception as error:
            last = traceback.format_exc().strip().splitlines()[-3:]
            self.note(f"{type(error).__name__}: {error}"[:150], what, "\n".join(last))
        if len(self.log.records) > logged_before:
            self.note("logged: " + self.log.records[-1].splitlines()[0][:150], what, self.log.records[-1])

    def note(self, key, what, detail):
        self.problems.setdefault(key, f"input: {what!r:.300}\n{detail[-800:]}")

    def tearDown(self):
        if self.problems:
            report = "\n\n".join(f"{key}\n{detail}" for key, detail in list(self.problems.items())[:8])
            self.fail(f"{len(self.problems)} different problem(s):\n\n{report}")


def handled_server_commands():
    """Every command and number the program reacts to, plus a few it does not."""
    return sorted(EventHandler(make_connection()).table) + ["999", "123456", "privmsg", "WALLOPS", ""]


def fresh_connections():
    """A connection that is signed in and in #test, and one still signing in, with SASL."""
    frame = FakeFrame(ignored=("eve",))
    signed_in = registered(make_connection(frame))
    signing_in = make_connection(FakeFrame(), password="pw")
    signing_in.handle_line(":irc.example.net CAP * LS :sasl multi-prefix")
    return signed_in, signing_in


class ServerLineTests(RobustTestCase):
    def test_every_command_with_every_number_of_awkward_parameters(self):
        rnd = random.Random(1)
        for command in handled_server_commands():
            for connection in fresh_connections():
                for prefix in PREFIXES:
                    for count in range(6):
                        params = [rnd.choice(WEIRD) for _ in range(count)]
                        if params and rnd.random() < 0.7:
                            params[-1] = ":" + params[-1] + " " + rnd.choice(WEIRD)
                        line = (prefix + command + " " + " ".join(params)).rstrip(" ")
                        self.attempt(line, connection.handle_line, line)

    def test_sensible_lines_with_one_awkward_word(self):
        # Proper lines, so each handler gets past its first checks, then one odd word.
        templates = [
            ":bob!u@h PRIVMSG #test :{}",
            ":bob!u@h PRIVMSG Apple :{}",
            ":bob!u@h NOTICE #test :{}",
            ":bob!u@h PRIVMSG #test :\x01ACTION {}\x01",
            ":bob!u@h PRIVMSG Apple :\x01{}\x01",
            ":bob!u@h JOIN {}",
            ":bob!u@h PART #test :{}",
            ":bob!u@h KICK #test {} :bye",
            ":bob!u@h KICK #test Apple :{}",
            ":bob!u@h NICK {}",
            ":Apple!u@h NICK {}",
            ":bob!u@h QUIT :{}",
            ":bob!u@h MODE #test {} bob",
            ":bob!u@h MODE #test +o {}",
            ":bob!u@h TOPIC #test :{}",
            ":bob!u@h INVITE Apple {}",
            ":srv 332 Apple #test :{}",
            ":srv 353 Apple = #test :{} @bob +c",
            ":srv 005 Apple {} :are supported",
            ":srv 005 Apple PREFIX={} CHANTYPES={} :ok",
            ":srv 311 Apple {} u h * :real",
            ":srv 301 Apple bob :{}",
            ":srv 324 Apple #test {}",
            ":srv 433 * {} :taken",
            ":srv 474 Apple {} :banned",
            ":srv 904 Apple :{}",
            "PING :{}",
            "ERROR :{}",
            ":srv CAP * LS :{}",
            "AUTHENTICATE {}",
        ]
        for template in templates:
            for word in WEIRD:
                for connection in fresh_connections():
                    line = template.replace("{}", word)
                    self.attempt(line, connection.handle_line, line)

    def test_random_lines(self):
        rnd = random.Random(7)
        commands = handled_server_commands()
        connection = None
        for n in range(3000):
            if n % 200 == 0:
                connection = fresh_connections()[n // 200 % 2]
            assert connection is not None
            if rnd.random() < 0.05:
                line = "".join(chr(rnd.randrange(0, 0x3000)) for _ in range(rnd.randrange(0, 40)))
            else:
                params = [
                    rnd.choice(WEIRD) + rnd.choice(["", rnd.choice(WEIRD)]) for _ in range(rnd.randrange(6))
                ]
                if params and rnd.random() < 0.7:
                    params[-1] = ":" + params[-1]
                sep = " " if rnd.random() < 0.9 else "  "
                line = (
                    rnd.choice(PREFIXES) + rnd.choice(commands) + (sep + sep.join(params) if params else "")
                )
            self.attempt(line, connection.handle_line, line)


class TypedCommandTests(RobustTestCase):
    """Every server command (join, msg, kick ...) with every kind of argument, in
    every state: not connected, signed in and in a channel, and in no channel."""

    def states(self):
        not_connected = make_connection()
        in_channel = registered(make_connection())
        no_channel = registered(make_connection(), channels=())
        return {"not connected": not_connected, "in a channel": in_channel, "in no channel": no_channel}

    def test_every_server_command_with_every_argument(self):
        for state, connection in self.states().items():
            for command in CONNECTION_COMMANDS:
                if command == "reconnect":
                    continue  # it starts the network; the window tests cover it
                for argument in ARGUMENTS:
                    self.attempt((state, command, argument), connection.handle_command, command, argument)

    def test_nothing_sent_is_more_than_one_line(self):
        # A line break inside what is sent would let one command become two. This
        # goes through the real sending code, to the bytes that would go out.
        self.enterContext(mock.patch.object(server_connection.network, "in_loop", return_value=True))
        for channels in (("#test",), ()):
            writer = FakeWriter()
            connection = ServerConnection(FakeFrame(), make_profile())  # pyright: ignore[reportArgumentType]
            connection.writer = writer  # pyright: ignore[reportAttributeAccessIssue]
            connection.pacer.take = lambda: True
            connection.handle_line(":srv 001 Apple :Welcome")
            for channel in channels:
                connection.handle_line(f":Apple!u@h JOIN {channel}")
            for command in CONNECTION_COMMANDS:
                if command == "reconnect":
                    continue
                for argument in ARGUMENTS + ["a\r\nQUIT", "x\nJOIN #evil", "x\rPART #test", "a\x00b"]:
                    connection.handle_command(command, argument)
            lines = writer.data.decode("utf-8").split("\r\n")
            self.assertGreater(len(lines), 100)
            for line in lines:
                with self.subTest(line=line[:80]):
                    self.assertNotIn("\n", line)
                    self.assertNotIn("\r", line)
                    self.assertNotIn("\x00", line)
                    self.assertFalse(line.startswith(("QUIT", "JOIN #evil")), line)


class FakeWriter:
    """Stands in for the network connection, keeping the bytes written to it."""

    def __init__(self) -> None:
        self.data = b""

    def write(self, data: bytes) -> None:
        self.data += data

    def is_closing(self) -> bool:
        return False


class ScriptTests(RobustTestCase):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.mkdtemp(prefix="robust-scripts-", dir=support.TEST_APPDATA)

    def engine_with(self, text, name="robust.mrc"):
        host = FakeHost()
        engine = ScriptEngine(host, self.folder, os.path.join(self.folder, "vars.json"))
        path = os.path.join(self.folder, name)
        # A half character cannot be written as UTF-8, so it goes in as the bad bytes
        # a damaged file would have.
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8", "surrogatepass"))
        engine.load_file(path)
        return engine, host

    def test_every_script_function_with_awkward_arguments(self):
        shapes = [
            "",
            "a",
            "a,b",
            "a,b,c",
            "1,2,3,4",
            "-1,-1",
            "0,0",
            "$1",
            "$1-",
            "99999,99999",
            "a b c,32",
            "a b c,-1,32",
            ",",
            ",,,",
            "(,)",
            "x,9e999",
            "9e999",
            "9e999,9e999",
            "nan,inf",
            "\U0001f600,1",
            "%x,%x",
        ]
        lines = []
        for name in sorted(FUNCTIONS):
            for k, shape in enumerate(shapes):
                lines.append(f"alias f_{name}_{k} echo -a ${name}({shape})")
            lines.append(f"alias f_{name}_bare echo -a ${name} ${name}.x")
        engine, host = self.engine_with("\n".join(lines))
        for name in sorted(FUNCTIONS):
            for alias in [f"f_{name}_{k}" for k in range(len(shapes))] + [f"f_{name}_bare"]:
                for args in ("", "one two three", "\x00 \ud800"):
                    self.attempt((alias, args), engine.run_alias_from_user, alias, args)
                    host.run_timers()

    def test_every_script_command_with_awkward_arguments(self):
        names = sorted(set(ScriptCommands(engine=None).table) | {"timer", "timers", "timerx", ".timer"})  # pyright: ignore[reportArgumentType]
        lines = []
        for name in names:
            for k, argument in enumerate(ARGUMENTS):
                safe = argument.replace("\r", "").replace("\n", "")
                lines.append(f"alias c_{name.strip('.')}_{k} {name} {safe}")
        engine, host = self.engine_with("\n".join(lines))
        for name in names:
            for k in range(len(ARGUMENTS)):
                alias = f"c_{name.strip('.')}_{k}"
                self.attempt(alias, engine.run_alias_from_user, alias, "bob #test")
                self.attempt(alias + " timers", host.run_timers)

    def test_every_event_with_awkward_context(self):
        events = [
            "TEXT",
            "ACTION",
            "NOTICE",
            "JOIN",
            "PART",
            "KICK",
            "QUIT",
            "NICK",
            "CONNECT",
            "DISCONNECT",
            "TOPIC",
            "INVITE",
            "MODE",
            "OP",
            "DEOP",
            "INPUT",
            "OPEN",
            "START",
        ]
        text = "\n".join(
            f"on *:{event}:*:{{ echo -a $nick $chan $1- $target $knick $newnick | halt }}" for event in events
        )
        engine, _ = self.engine_with(text)
        for event in events:
            for word in WEIRD:
                context = {
                    "nick": word,
                    "chan": word,
                    "target": word,
                    "text": word + " " + word,
                    "server": "Libera",
                    "knick": word,
                    "newnick": word,
                }
                self.attempt((event, word), engine.fire, event, context)

    def test_random_scripts(self):
        bits = [
            "alias a {",
            "alias b",
            "on *:TEXT:*:#:{",
            "on *:JOIN:#:",
            "on 1:TEXT:!hi*:*:",
            "}",
            "{",
            "if (",
            ")",
            "elseif",
            "else",
            "while (",
            "var %x = 1",
            "set %y $calc(1/0)",
            "inc %x",
            "dec %x",
            "echo -a hi",
            "msg $chan hi",
            "notice $nick x",
            "describe $chan x",
            "halt",
            "return $1",
            "break",
            "continue",
            "timer 1 1 echo x",
            "timerx 0 0 b",
            ".timer off",
            "$calc(",
            "$calc(2**9999)",
            "$calc(9e999)",
            "$len($1-)",
            "$mid($1,-5,99)",
            "$left(x,-1)",
            "$gettok($1,0,32)",
            "$str(x,99999)",
            "$chr(0)",
            "$chr(-1)",
            "$chr(9999999)",
            "$rand(5,1)",
            "$iif(1,2,3)",
            "$nick",
            "$chan",
            "$me",
            "$1",
            "$2-",
            "$0",
            "$+",
            "$!me",
            "%x",
            "%%",
            "$$1",
            "$($1,2)",
            "$eval($1,3)",
            "(1 == 1)",
            "($1 isin $2)",
            "(a iswm *)",
            "//echo $1",
            "/",
            ";",
            "|",
            "$&",
            "\\",
            "[",
            "]",
            "$a(",
            "unset %x",
            "unset",
            "set",
            "var",
            "$asctime(-1)",
            "$round(1.5,-2)",
            "$base(z,36,2)",
            "$regex(a,(()",
            "raw PRIVMSG x",
            "quote x",
        ]
        rnd = random.Random(3)
        for n in range(400):
            text = "\n".join(
                " ".join(rnd.choice(bits) for _ in range(rnd.randrange(1, 7)))
                for _ in range(rnd.randrange(1, 12))
            )
            try:
                engine, host = self.engine_with(text, f"r{n % 5}.mrc")
            except Exception:
                self.note("loading raised", text, traceback.format_exc())
                continue
            for event in ("TEXT", "JOIN", "ACTION"):
                context = {
                    "nick": rnd.choice(WEIRD),
                    "chan": "#test",
                    "target": "#test",
                    "text": " ".join(rnd.choice(WEIRD) for _ in range(3)),
                    "server": "Libera",
                }
                self.attempt(text, engine.fire, event, context)
            for name in ("a", "b"):
                self.attempt(text, engine.run_alias_from_user, name, rnd.choice(WEIRD))
            self.attempt(text, host.run_timers)


JUNK = [
    None,
    True,
    False,
    0,
    -1,
    1,
    70000,
    1.5,
    "",
    "x",
    " ",
    "irc.x",
    [],
    {},
    ["a"],
    {"a": 1},
    [["a", "b"]],
    [["a", "b", "c"]],
    "a" * 2000,
    "dpapi:",
    "dpapi:!!!",
    "dpapi:AAAA",
    float("nan"),
    10**30,
]


class SettingsFileTests(RobustTestCase):
    """A settings file edited by hand, damaged, or from another version must
    still load into settings the program can use."""

    def check_usable(self, data):
        settings = settings_from_data(data, [])
        for profile in settings.servers:
            assert isinstance(profile.port, int) and 1 <= profile.port <= 65535, ("port", profile.port)
            for name in ("server", "nick"):
                value = getattr(profile, name)
                assert isinstance(value, str) and value.strip() and " " not in value, (name, value)
            for f in fields(ServerProfile):
                default = getattr(ServerProfile(), f.name)
                assert type(getattr(profile, f.name)) is type(default), (f.name, getattr(profile, f.name))
        assert len({p.id for p in settings.servers}) == len(settings.servers), "repeated ids"
        assert len({p.name.lower() for p in settings.servers}) == len(settings.servers), "repeated names"
        for f in fields(DEFAULT_SETTINGS):
            value, default = getattr(settings, f.name), getattr(DEFAULT_SETTINGS, f.name)
            assert type(value) is type(default), (f.name, value)
            if isinstance(value, tuple) and f.name != "servers":
                for item in value:
                    assert item and isinstance(item, (str, tuple)), (f.name, item)

    def test_every_setting_with_every_wrong_value(self):
        keys = [f.name for f in fields(DEFAULT_SETTINGS)] + ["server", "port", "nick", "channels", "x"]
        for key in keys:
            for junk in JUNK:
                data = {key: junk}
                self.attempt(data, self.check_usable, data)

    def test_every_server_detail_with_every_wrong_value(self):
        keys = [f.name for f in fields(ServerProfile)] + ["password_locked", "y"]
        for key in keys:
            for junk in JUNK:
                data = {"servers": [{"name": "A", "server": "irc.a", key: junk}]}
                self.attempt(data, self.check_usable, data)

    def test_random_files(self):
        rnd = random.Random(5)
        keys = [f.name for f in fields(DEFAULT_SETTINGS)] + ["server", "port", "nick", "x"]
        profile_keys = [f.name for f in fields(ServerProfile)] + ["password_locked", "y"]
        for _ in range(1500):
            data = {k: rnd.choice(JUNK) for k in rnd.sample(keys, rnd.randrange(len(keys)))}
            if rnd.random() < 0.7:
                data["servers"] = [
                    {k: rnd.choice(JUNK) for k in rnd.sample(profile_keys, rnd.randrange(len(profile_keys)))}
                    if rnd.random() < 0.9
                    else rnd.choice(JUNK)
                    for _ in range(rnd.randrange(4))
                ]
            self.attempt(data, self.check_usable, data)


if __name__ == "__main__":
    unittest.main()
