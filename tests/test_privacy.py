"""Version 33: privacy extras. Connecting through a proxy such as Tor (proxy.py),
and scripts asking before they send raw lines (script_host.py)."""

import asyncio
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

from support import FakeFrame, make_connection

from simple_irc.network import proxy, server_connection
from simple_irc.network.proxy import Proxy, ProxyError, parse_proxy, socks_address
from simple_irc.network.server_connection import explain_connect_error
from simple_irc.scripting.script_host import ScriptHost
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_profile,
    clean_raw_allowed,
    settings_from_data,
    validate_profile,
)
from simple_irc.ui.scripts_support import Scripting
from simple_irc.ui.typed_commands import HELP

BOXES = {"name": "Libera", "server": "irc.libera.chat", "port": "6697", "nick": "Apple"}


class ParseTests(unittest.TestCase):
    def test_blank_means_none(self):
        self.assertIsNone(parse_proxy(""))
        self.assertIsNone(parse_proxy("   "))

    def test_tor(self):
        self.assertEqual(parse_proxy(" TOR "), Proxy("socks5", "127.0.0.1", 9050, tor=True))
        self.assertEqual(str(parse_proxy("tor")), "Tor")

    def test_forms(self):
        self.assertEqual(parse_proxy("socks5://127.0.0.1:9150"), Proxy("socks5", "127.0.0.1", 9150))
        self.assertEqual(parse_proxy("socks5h://proxy.example:1080"), Proxy("socks5", "proxy.example", 1080))
        self.assertEqual(parse_proxy("proxy.example:1080"), Proxy("socks5", "proxy.example", 1080))
        self.assertEqual(parse_proxy("HTTP://proxy.example:8080/"), Proxy("http", "proxy.example", 8080))
        self.assertEqual(parse_proxy("socks5://[::1]:1080"), Proxy("socks5", "::1", 1080))
        self.assertEqual(str(parse_proxy("http://p:8080")), "the web proxy at p port 8080")

    def test_problems(self):
        for text, words in (
            ("ftp://p:21", "Only SOCKS5 and web"),
            ("socks5://user:secret@p:1080", "login name or password"),
            ("socks5://p", "port at the end"),
            ("socks5://p:99999", "not written in a way"),
            ("socks5://p:1080/path", "not written in a way"),
            ("socks5://:1080", "not written in a way"),
        ):
            with self.subTest(text=text), self.assertRaises(ProxyError) as caught:
                parse_proxy(text)
            self.assertIn(words, str(caught.exception))


class SettingsTests(unittest.TestCase):
    def test_checked_in_the_server_window(self):
        profile, problem, box = validate_profile({**BOXES, "proxy": "tor"}, [])
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual(profile.proxy, "tor")
        profile, problem, box = validate_profile({**BOXES, "proxy": "socks5://p"}, [])
        self.assertIsNone(profile)
        self.assertEqual(box, "proxy")
        self.assertIn("port", problem or "")
        profile, _, _ = validate_profile(BOXES, [])
        self.assertEqual(profile.proxy if profile else None, "")

    def test_kept_in_the_settings_file(self):
        profile = clean_profile({"server": "irc.libera.chat", "proxy": " tor "}, set(), set())
        self.assertEqual(profile.proxy if profile else None, "tor")

    def test_scripts_ask_by_default(self):
        self.assertTrue(DEFAULT_SETTINGS.scripts_ask_raw)
        self.assertEqual(DEFAULT_SETTINGS.scripts_raw_allowed, ())
        settings = settings_from_data(
            {"scripts_ask_raw": False, "scripts_raw_allowed": ["A.mrc", "a.mrc", "x/y"]}
        )
        self.assertFalse(settings.scripts_ask_raw)
        self.assertEqual(settings.scripts_raw_allowed, ("a.mrc",))
        self.assertEqual(clean_raw_allowed("nonsense"), ())
        self.assertEqual(clean_raw_allowed(["c:evil", " B.MRC ", 5]), ("b.mrc",))

    def test_in_the_help(self):
        self.assertIn("slash scriptraw", HELP)


class AddressTests(unittest.TestCase):
    def test_names_go_to_the_proxy_unlooked_up(self):
        self.assertEqual(socks_address("irc.libera.chat"), b"\x03\x0firc.libera.chat")

    def test_numbers(self):
        self.assertEqual(socks_address("10.0.0.1"), b"\x01\x0a\x00\x00\x01")
        self.assertEqual(socks_address("::1"), b"\x04" + b"\x00" * 15 + b"\x01")

    def test_too_long(self):
        with self.assertRaises(ProxyError):
            socks_address("a" * 63 + "." + "b" * 63 + "." + "c" * 63 + "." + "d" * 63 + ".example")


def run(coroutine):
    return asyncio.run(asyncio.wait_for(coroutine, 5))


async def fake_socks(reply=0, method=0):
    """A SOCKS5 proxy on this computer. Records what it was asked, and after
    connecting, sends back whatever it gets with "echo: " in front."""
    asked = {}

    async def handle(reader, writer):
        asked["greeting"] = await reader.readexactly(3)
        writer.write(bytes([5, method]))
        if method != 0:
            writer.close()
            return
        head = await reader.readexactly(4)
        length = (await reader.readexactly(1))[0]
        asked["request"] = head + bytes([length]) + await reader.readexactly(length + 2)
        writer.write(bytes([5, reply, 0, 1, 127, 0, 0, 1, 0, 80]))
        if reply != 0:
            writer.close()
            return
        line = await reader.readline()
        writer.write(b"echo: " + line)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], asked


async def fake_web_proxy(status=b"200 Connection established"):
    asked = {}

    async def handle(reader, writer):
        asked["head"] = await reader.readuntil(b"\r\n\r\n")
        writer.write(b"HTTP/1.1 " + status + b"\r\nVia: test\r\n\r\n")
        line = await reader.readline()
        writer.write(b"echo: " + line)
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1], asked


class ThroughTests(unittest.TestCase):
    def test_socks5(self):
        async def go():
            server, port, asked = await fake_socks()
            async with server:
                reader, writer = await proxy.open_through(
                    Proxy("socks5", "127.0.0.1", port), "irc.libera.chat", 6697, 4096
                )
                writer.write(b"NICK Apple\r\n")
                answer = await reader.readline()
                writer.close()
            return asked, answer

        asked, answer = run(go())
        self.assertEqual(asked["greeting"], b"\x05\x01\x00")
        self.assertEqual(asked["request"], b"\x05\x01\x00\x03\x0firc.libera.chat\x1a\x29")  # port 6697
        self.assertEqual(answer, b"echo: NICK Apple\r\n")

    def test_socks5_refuses(self):
        async def go():
            server, port, _ = await fake_socks(reply=0xF0)
            async with server:
                await proxy.open_through(
                    Proxy("socks5", "127.0.0.1", port, tor=True), "abc.onion", 6697, 4096
                )

        with self.assertRaises(ProxyError) as caught:
            run(go())
        self.assertEqual(
            str(caught.exception), "Tor could not connect to abc.onion: the onion service could not be found."
        )

    def test_socks5_wants_a_login(self):
        async def go():
            server, port, _ = await fake_socks(method=2)
            async with server:
                await proxy.open_through(Proxy("socks5", "127.0.0.1", port), "irc.example", 6697, 4096)

        with self.assertRaises(ProxyError) as caught:
            run(go())
        self.assertIn("it needs a login, which is not supported", str(caught.exception))

    def test_web_proxy(self):
        async def go():
            server, port, asked = await fake_web_proxy()
            async with server:
                reader, writer = await proxy.open_through(
                    Proxy("http", "127.0.0.1", port), "irc.libera.chat", 6697, 4096
                )
                writer.write(b"hello\r\n")
                answer = await reader.readline()
                writer.close()
            return asked, answer

        asked, answer = run(go())
        self.assertEqual(
            asked["head"], b"CONNECT irc.libera.chat:6697 HTTP/1.1\r\nHost: irc.libera.chat:6697\r\n\r\n"
        )
        self.assertEqual(answer, b"echo: hello\r\n")

    def test_web_proxy_refuses(self):
        async def go():
            server, port, _ = await fake_web_proxy(b"403 Forbidden")
            async with server:
                await proxy.open_through(Proxy("http", "127.0.0.1", port), "irc.example", 6697, 4096)

        with self.assertRaises(ProxyError) as caught:
            run(go())
        self.assertIn("it refused, saying 403 Forbidden", str(caught.exception))

    def test_nothing_listening(self):
        async def go():
            server = await asyncio.start_server(lambda r, w: None, "127.0.0.1", 0)
            port = server.sockets[0].getsockname()[1]
            server.close()
            await server.wait_closed()
            await proxy.open_through(Proxy("socks5", "127.0.0.1", port, tor=True), "irc.example", 6697, 4096)

        with self.assertRaises(ProxyError) as caught:
            run(go())
        self.assertTrue(str(caught.exception).startswith("Tor did not answer"))
        self.assertTrue(str(caught.exception).endswith("Check that Tor is running."))


class ConnectionTests(unittest.TestCase):
    def test_open_stream_goes_through_the_proxy_then_secures_it(self):
        writer = mock.Mock()
        writer.start_tls = mock.AsyncMock()

        async def through(chosen, host, port, limit):
            self.assertEqual(
                (chosen.host, chosen.port, host, port), ("127.0.0.1", 9050, "irc.libera.chat", 6697)
            )
            return "reader", writer

        with mock.patch.object(proxy, "open_through", through):
            result = run(server_connection.open_stream("irc.libera.chat", 6697, "", "tor"))
        self.assertEqual(result, ("reader", writer))
        self.assertEqual(writer.start_tls.call_args.kwargs["server_hostname"], "irc.libera.chat")

    def test_no_proxy_connects_directly(self):
        with (
            mock.patch.object(proxy, "open_through") as through,
            mock.patch.object(
                server_connection.asyncio, "open_connection", mock.AsyncMock(return_value=("r", "w"))
            ) as direct,
        ):
            self.assertEqual(run(server_connection.open_stream("irc.libera.chat", 6697)), ("r", "w"))
        through.assert_not_called()
        self.assertEqual(direct.call_args.args, ("irc.libera.chat", 6697))

    def test_a_proxy_problem_in_plain_words(self):
        said = explain_connect_error(
            ProxyError("Tor did not answer (refused). Check that Tor is running."), "irc.x", 6697
        )
        self.assertEqual(
            said,
            "Could not connect to irc.x: Tor did not answer (refused). Check that Tor is running.",
        )
        said = explain_connect_error(
            ProxyError("the web proxy at p port 1 could not connect: it failed."), "x", 1
        )
        self.assertEqual(
            said,
            "Could not connect to x: the web proxy at p port 1 could not connect: it failed. "
            "Check the proxy in this server's settings.",
        )

    def test_connecting_says_the_proxy(self):
        conn = make_connection(proxy="tor")
        self.assertEqual(conn.through(), ", through Tor")
        self.assertEqual(make_connection(proxy="").through(), "")
        self.assertEqual(make_connection(proxy="ftp://x:1").through(), "")

    def test_changing_the_proxy_reconnects(self):
        conn = make_connection(proxy="")
        old = conn.profile
        conn.profile = replace(old, proxy="tor")
        with mock.patch.object(conn, "request_reconnect") as reconnect:
            conn.apply_connection_changes(old)
        reconnect.assert_called_once_with("settings")


class RawFrame(FakeFrame):
    def __init__(self, **settings):
        super().__init__(**settings)
        self.active = SimpleNamespace(connected=True, send_raw=mock.Mock())  # pyright: ignore
        self.saved = 0

    def set_scripts_raw_allowed(self, names):
        self.settings = replace(self.settings, scripts_raw_allowed=clean_raw_allowed(list(names)))
        self.saved += 1
        return True


class RawLineTests(unittest.TestCase):
    def host(self, answer=True, **settings):
        frame = RawFrame(**settings)
        host = ScriptHost(frame)  # pyright: ignore[reportArgumentType]
        host.ask_raw = mock.Mock(return_value=answer)
        return frame, host

    def test_yes_is_remembered(self):
        frame, host = self.host(answer=True)
        host.raw_line("PRIVMSG x :1", "Tools.mrc")
        host.raw_line("PRIVMSG x :2", "Tools.mrc")
        host.ask_raw.assert_called_once_with("Tools.mrc", "PRIVMSG x :1")  # pyright: ignore
        self.assertEqual(frame.settings.scripts_raw_allowed, ("tools.mrc",))
        self.assertEqual(frame.active.send_raw.call_count, 2)  # pyright: ignore

    def test_no_blocks_until_restart(self):
        frame, host = self.host(answer=False)
        host.raw_line("PRIVMSG x :1", "evil.mrc")
        host.raw_line("PRIVMSG x :2", "evil.mrc")
        host.ask_raw.assert_called_once()  # pyright: ignore
        frame.active.send_raw.assert_not_called()  # pyright: ignore
        self.assertEqual(len([t for t in frame.texts() if t.startswith("Blocked evil.mrc")]), 1)
        self.assertEqual(frame.settings.scripts_raw_allowed, ())

    def test_each_script_asks_for_itself(self):
        frame, host = self.host(answer=True, scripts_raw_allowed=("a.mrc",))
        host.raw_line("PING a", "A.mrc")
        host.ask_raw.assert_not_called()  # pyright: ignore
        host.raw_line("PING b", "b.mrc")
        host.ask_raw.assert_called_once()  # pyright: ignore

    def test_switched_off(self):
        frame, host = self.host(scripts_ask_raw=False)
        host.raw_line("PING a", "a.mrc")
        host.ask_raw.assert_not_called()  # pyright: ignore
        frame.active.send_raw.assert_called_once_with("PING a")  # pyright: ignore

    def test_only_one_question_at_a_time(self):
        frame, host = self.host()

        def ask(script, line):
            host.raw_line("PING again", script)  # a timer firing while the question is open
            return True

        host.ask_raw = mock.Mock(side_effect=ask)
        host.raw_line("PING first", "t.mrc")
        self.assertEqual(host.ask_raw.call_count, 1)
        frame.active.send_raw.assert_called_once_with("PING first")  # pyright: ignore

    def test_the_engine_says_which_script(self):
        import os
        import tempfile

        import support

        from simple_irc.scripting.mirc_engine import ScriptEngine

        frame, host = self.host()
        host.raw_line = mock.Mock()
        host.raw = mock.Mock()
        folder = tempfile.mkdtemp(prefix="scripts-", dir=support.TEST_APPDATA)
        engine = ScriptEngine(host, folder, os.path.join(folder, "vars.json"))
        path = os.path.join(folder, "Tools.mrc")
        with open(path, "w", encoding="utf-8") as file:
            file.write("alias go {\n  raw PING x\n  quote PING y\n  mode #a +m\n}\n")
        self.assertTrue(engine.load_file(path)[0])
        engine.run_alias_from_user("go", "")
        self.assertEqual(
            host.raw_line.call_args_list, [mock.call("PING x", "Tools.mrc"), mock.call("PING y", "Tools.mrc")]
        )
        host.raw.assert_called_once()  # mode is not a raw line, and does not ask


class ScriptRawCommandTests(unittest.TestCase):
    def make(self, allowed=()):
        frame = RawFrame(scripts_raw_allowed=allowed)
        scripting = Scripting(frame)  # pyright: ignore[reportArgumentType]
        scripting.host = ScriptHost(frame)  # pyright: ignore[reportArgumentType]
        return frame, scripting

    def test_list_and_forget(self):
        frame, scripting = self.make(("a.mrc", "b.mrc"))
        scripting.command("scriptraw", "")
        self.assertTrue(frame.last().text.startswith("Scripts allowed to send raw lines: a.mrc, b.mrc."))
        scripting.command("scriptraw", "forget A")
        self.assertEqual(frame.last().text, "a.mrc must ask again before sending raw lines.")
        self.assertEqual(frame.settings.scripts_raw_allowed, ("b.mrc",))

    def test_forgetting_a_no(self):
        frame, scripting = self.make()
        assert scripting.host is not None
        scripting.host.refused.add("evil.mrc")
        scripting.command("scriptraw", "forget evil.mrc")
        self.assertNotIn("evil.mrc", scripting.host.refused)
        self.assertEqual(
            frame.last().text, "evil.mrc was not allowed to send raw lines. It will ask if it tries."
        )

    def test_nothing_allowed_and_mistakes(self):
        frame, scripting = self.make()
        scripting.command("scriptraw", "")
        self.assertEqual(frame.last().text, "No script has been allowed to send raw lines.")
        scripting.command("scriptraw", "remove x")
        self.assertEqual(frame.last().text, "Usage: /scriptraw, or /scriptraw forget name")


if __name__ == "__main__":
    unittest.main()
