"""Release 9.1: the security reports on GitHub, issues 1 to 11. Nothing here touches the
internet or another computer: connections are pretend ones."""

import asyncio
import json
import time
import unittest
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import cast
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.network import dcc, link_titles, scram
from simple_irc.scripting.script_host import ScriptHost
from simple_irc.settings import backup
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui import scripts_support, typed_kept
from test_scram import NONCE, SERVER_FIRST, encoded
from test_window import WindowTestCase, settle


class BackupTests(unittest.TestCase):
    """Issue 1: no NickServ password or channel key in a backup."""

    def test_secrets_left_out(self):
        settings = {
            "servers": [
                {
                    "name": "Libera",
                    "connect_commands": "/msg NickServ IDENTIFY hunter2",
                    "channels": "#linux, #c key, #secret hunter3",
                    "password": "x",
                }
            ]
        }
        text = backup.without_passwords(json.dumps(settings))
        self.assertNotIn("hunter2", text)
        self.assertNotIn("hunter3", text)
        self.assertNotIn('"key', text.replace('"keys', ""))
        server = json.loads(text)["servers"][0]
        self.assertEqual(server["channels"], "#linux, #c, #secret")
        self.assertNotIn("password", server)
        self.assertIn("nor channel passwords", backup.ABOUT_TEXT)


class KeptTypingTests(WindowTestCase):
    """Issue 2: nothing typed to NickServ, nor /mode, is kept."""

    settings_changes = {"keep_typed": True}

    def test_services_and_mode(self):
        self.assertFalse(typed_kept.keepable("IDENTIFY hunter2"))
        self.assertFalse(typed_kept.keepable("/mode #c +k secret"))
        self.assertFalse(typed_kept.keepable("/amsg hi"))
        self.assertTrue(typed_kept.keepable("hello all"))
        self.assertTrue(typed_kept.keepable("join us at 5"))  # only services words without a slash
        conn = self.sign_in()
        conn.switch_to(conn.open_query("NickServ"))
        self.frame.input_box.SetValue("info hunter2")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        conn.switch_to("#test")
        self.frame.input_box.SetValue("hello all")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        typed_kept.save(self.frame)
        self.assertEqual(self.frame.settings.typed_lines, ("hello all",))


class FakeSocket:
    def __init__(self, far):
        self.far = far
        self.closed = False

    def getpeername(self):
        return (self.far, 80)

    def close(self):
        self.closed = True


class LinkTitleTests(unittest.TestCase):
    """Issues 3 and 4: no titles through a proxy, nothing on your own network, and limits."""

    def test_public_addresses_only(self):
        for address in (
            "127.0.0.1",
            "192.168.1.1",
            "10.0.0.1",
            "169.254.169.254",
            "::1",
            "100.64.0.1",
            "0.0.0.0",
        ):
            self.assertFalse(link_titles.public(address), address)
        self.assertFalse(link_titles.public("::ffff:192.168.1.1"))
        self.assertTrue(link_titles.public("8.8.8.8"))

    def test_connection_refused_before_sending(self):
        for far in ("127.0.0.1", "192.168.1.1"):
            sock = FakeSocket(far)
            with (
                mock.patch.object(link_titles.socket, "create_connection", return_value=sock),
                self.assertRaises(OSError),
            ):
                link_titles.checked_connection(("example.com", 80))
            self.assertTrue(sock.closed)
        sock = FakeSocket("8.8.8.8")
        with mock.patch.object(link_titles.socket, "create_connection", return_value=sock):
            self.assertIs(link_titles.checked_connection(("example.com", 80)), sock)

    def test_redirects(self):
        handler = link_titles.FewRedirects()
        request = urllib.request.Request("https://example.com/")
        with self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, "Found", {}, "ftp://example.com/x")
        self.assertEqual(handler.max_redirections, 3)

    def test_no_titles_through_a_proxy(self):
        conn = make_connection(FakeFrame(link_titles=True), proxy="tor")
        registered(conn)
        with mock.patch.object(link_titles, "fetch_title") as fetch:
            conn.handle_line(":bob!u@h PRIVMSG #test :see https://example.com/a")
            conn.handle_line(":bob!u@h PRIVMSG #test :and https://example.com/b")
        fetch.assert_not_called()
        notes = [m for m in conn.frame.messages if m.text == link_titles.PROXY_NOTE]
        self.assertEqual(len(notes), 1)
        self.assertFalse(notes[0].speak)

    def test_at_most_two_at_once(self):
        conn = make_connection(FakeFrame(link_titles=True))
        registered(conn)
        started = []
        with mock.patch.object(link_titles.threading, "Thread") as thread:
            thread.return_value.start = lambda: started.append(1)
            for n in range(5):
                link_titles.say_title(conn, f"https://example.com/{n}", "#test")
        self.assertEqual(len(started), 2)
        for _ in range(2):
            link_titles.BUSY.release()


class ScramTests(unittest.TestCase):
    """Issue 5: "signed in" is not believed before the server has proved itself."""

    def test_903_too_soon(self):
        with mock.patch.object(scram.secrets, "token_urlsafe", return_value=NONCE):
            conn = make_connection(password="pencil", account="user", scram=True)
            conn.caps.start()
            conn.handle_line(":srv CAP * LS :sasl=SCRAM-SHA-256,PLAIN")
            conn.handle_line(":srv CAP * ACK :sasl")
            conn.handle_line("AUTHENTICATE +")
            conn.handle_line("AUTHENTICATE " + encoded(SERVER_FIRST))
            conn.handle_line(":srv 903 user :SASL authentication successful")
        self.assertFalse(conn.sign_in.signed_in)
        self.assertTrue(any("was not believed" in text for text in conn.frame.texts()))


class FakeWriter:
    def __init__(self, far):
        self.far = far
        self.closed = False

    def get_extra_info(self, name):
        return (self.far, 5000) if name == "peername" and self.far else None

    def close(self):
        self.closed = True


def writer(far) -> asyncio.StreamWriter:
    return cast(asyncio.StreamWriter, FakeWriter(far))


class DccTests(unittest.TestCase):
    """Issues 6 to 9."""

    def test_home_network_offers(self):
        for text in ("192.168.1.1", "10.0.0.5", "100.64.1.1"):
            problem = dcc.address_problem(dcc.parse_address(text), 5000)
            self.assertIn("your own network", problem, text)
            self.assertEqual(dcc.address_problem(dcc.parse_address(text), 5000, server_private=True), "")
        self.assertEqual(dcc.address_problem(dcc.parse_address("8.8.8.8"), 5000), "")

    def test_offer_refused_from_a_public_server(self):
        conn = make_connection(FakeFrame(dcc=True))
        registered(conn)
        conn.handle_line(":bob!u@h PRIVMSG Apple :\x01DCC CHAT chat 3232235777 5000\x01")  # 192.168.1.1
        self.assertTrue(any("your own network" in m.text for m in conn.frame.messages))

    def test_only_the_person_offered_to(self):
        expected = dcc.parse_address("1.0.0.1")
        self.assertTrue(dcc.from_expected(writer("1.0.0.1"), expected))
        self.assertTrue(dcc.from_expected(writer("::ffff:1.0.0.1"), expected))
        self.assertFalse(dcc.from_expected(writer("8.8.4.4"), expected))
        self.assertTrue(dcc.from_expected(writer("8.8.4.4"), None))  # hidden: as before
        # Release 9.3: someone on your own network only with a reason to think it is them.
        public = dcc.parse_address("1.1.1.1")
        self.assertFalse(dcc.from_expected(writer("192.168.1.20"), public))  # café Wi-Fi
        self.assertTrue(dcc.from_expected(writer("192.168.1.20"), public, local_ok=True))
        self.assertTrue(dcc.local_reason(public, "1.1.1.1", False))  # behind the same router
        self.assertFalse(dcc.local_reason(public, "9.9.9.9", False))
        self.assertTrue(dcc.local_reason(public, "9.9.9.9", True))  # the server is on your network
        self.assertTrue(dcc.local_reason(dcc.parse_address("10.0.0.7"), "9.9.9.9", False))
        self.assertTrue(dcc.local_reason(None, "9.9.9.9", False))
        self.assertTrue(dcc.from_expected(writer("2606:4700::1111"), expected))  # IPv6 against IPv4
        conn = make_connection(FakeFrame(dcc=True))
        registered(conn)
        conn.handle_line(":bob!u@1.0.0.1 PRIVMSG Apple :hi")
        conn.handle_line(":carol!u@cloaked/carol PRIVMSG Apple :hi")
        self.assertEqual(conn.dcc.expected_address("Bob"), expected)
        self.assertIsNone(conn.dcc.expected_address("carol"))
        self.assertIsNone(conn.dcc.expected_address("nobody"))

    def test_chat_flood_mostly_quiet(self):
        conn = make_connection(FakeFrame(dcc=True))
        registered(conn)
        transfer = conn.dcc.new(dcc.CHAT, "bob")
        lines = b"".join(f"line {n}\n".encode() for n in range(15))

        async def run():
            reader = asyncio.StreamReader()
            reader.feed_data(lines)
            reader.feed_eof()
            await conn.dcc.chat(transfer, reader, mock.Mock())

        asyncio.run(run())
        chat = [m for m in conn.frame.messages if m.text.startswith("Direct chat from bob")]
        self.assertEqual(len(chat), 15)
        self.assertLessEqual(sum(m.speak for m in chat), 2)
        self.assertEqual(sum(m.mention for m in chat), 1)
        self.assertTrue(any("13 more lines from bob" in m.text for m in conn.frame.messages))

    def test_private_server_check(self):
        conn = make_connection(FakeFrame(dcc=True))
        conn.writer = writer("192.168.1.5")
        self.assertTrue(dcc.server_is_private(conn))
        conn.writer = writer("127.0.0.1")  # a bouncer on this computer
        self.assertFalse(dcc.server_is_private(conn))
        conn.writer = writer("192.168.1.5")
        conn.profile = replace(conn.profile, proxy="tor")
        self.assertFalse(dcc.server_is_private(conn))

    def test_file_names_and_kinds(self):
        self.assertEqual(dcc.safe_name("CON .txt"), "_CON .txt")
        self.assertEqual(dcc.safe_name("com1 .log"), "_com1 .log")
        self.assertIn("can run programs", dcc.risky_note("disk.iso"))
        self.assertIn("can run programs", dcc.risky_note("help.chm"))
        self.assertIn("programs inside", dcc.risky_note("stuff.zip"))
        with mock.patch("builtins.open", side_effect=OSError("FAT32")):
            self.assertFalse(dcc.mark_from_internet(Path("x.txt")))


class ScriptTests(WindowTestCase):
    """Issues 10 and 11."""

    def test_errors_cleaned_and_limited(self):
        host = ScriptHost(self.frame)
        before = len(self.speaker.spoken)
        for _ in range(10):
            host.report("Script error in calc.mrc: could not work out: \u202eevil\x034red" + "x" * 300)
        settle()
        settle_lines = [line for line in self.lines() if "Script error in calc.mrc" in line]
        self.assertEqual(len(settle_lines), 10)
        self.assertNotIn("\u202e", settle_lines[-1])
        self.assertNotIn("\x03", settle_lines[-1])
        self.assertLessEqual(len(settle_lines[-1]), 220)
        spoken = [s for s in self.speaker.spoken[before:] if "Script error in calc.mrc" in s]
        self.assertEqual(len(spoken), 1)

    def test_load_only_from_the_scripts_folder(self):
        for name in (
            "\\\\host\\share\\x.mrc",
            "//host/share/x.mrc",
            "C:\\x.mrc",
            "..\\x.mrc",
            "a/../../x.mrc",
        ):
            self.assertIsNone(scripts_support.script_path(name), name)
        self.assertIsNotNone(scripts_support.script_path("myscript.mrc"))
        engine = mock.Mock()
        with (
            mock.patch.object(self.frame.scripting, "engine", engine),
            mock.patch.object(Path, "resolve") as resolve,
        ):
            self.frame.commands.handle("/load \\\\1.2.3.4\\scripts\\cool")
        settle()
        resolve.assert_not_called()
        engine.load_file.assert_not_called()  # Windows never looks at the network path
        self.assertIn("only be loaded from your scripts folder", self.speaker.spoken[-1])


class SpeakToggleTests(WindowTestCase):
    """Release 9.2: /speak toggle, Control+Shift+9, turns one channel off and back again."""

    def test_off_and_back(self):
        conn = self.sign_in()
        self.frame.commands.handle("/speak mentions")
        self.frame.commands.handle("/speak toggle")
        settle()
        self.assertEqual(conn.chosen_speech_mode("#test"), "off")
        self.assertIn("Nothing in #test is spoken.", self.speaker.spoken[-1])
        self.frame.commands.handle("/speak toggle")
        settle()
        self.assertEqual(conn.chosen_speech_mode("#test"), "mentions")
        self.frame.commands.handle("/speak toggle")
        self.frame.commands.handle("/speak toggle")
        self.assertEqual(conn.chosen_speech_mode("#test"), "mentions")
        self.frame.commands.handle("/speak off")
        self.frame.commands.handle("/speak toggle")  # nothing remembered: everything
        self.assertEqual(conn.chosen_speech_mode("#test"), "all")
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+9"], "/speak toggle")


class SlowSiteTests(unittest.TestCase):
    """Release 9.3 (issue 17): the time limit covers a site's first reply too."""

    def test_a_slow_first_reply_is_cut(self):
        import socket
        import threading

        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        stop = threading.Event()

        def drip():
            client, _ = server.accept()
            with client:
                for byte in b"HTTP/1.1 200 OK\r\n":
                    if stop.wait(0.5):
                        return
                    try:
                        client.send(bytes([byte]))
                    except OSError:
                        return

        threading.Thread(target=drip, daemon=True).start()
        started = time.monotonic()
        with (
            mock.patch.object(link_titles, "public", return_value=True),
            mock.patch.object(link_titles, "DEADLINE", 1.5),
            self.assertRaises(OSError),
        ):
            link_titles.fetch_title(f"http://127.0.0.1:{port}/")
        stop.set()
        server.close()
        self.assertLess(time.monotonic() - started, 4)


class EveryTypingPathTests(WindowTestCase):
    """Release 9.3 (issue 18): every way into the typing history is checked for NickServ."""

    settings_changes = {"keep_typed": True}

    def test_only_one_way_in(self):
        source = Path(support.SRC) / "simple_irc"
        found = [
            f"{path.name}:{number}"
            for path in source.rglob("*.py")
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
            if "history.add(" in line
        ]
        self.assertEqual(len(found), 1, found)
        self.assertTrue(found[0].startswith("typed_kept.py"), found)

    def test_control_enter_and_escape_in_nickserv(self):
        conn = self.sign_in()
        conn.switch_to(conn.open_query("NickServ"))
        self.frame.several.kept.append("VERIFY REGISTER Apple code1")
        self.frame.input_box.SetValue("second secret")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        typed_kept.add_to_history(self.frame, "cleared secret")
        conn.switch_to("#test")
        typed_kept.add_to_history(self.frame, "hello all")
        typed_kept.save(self.frame)
        self.assertEqual(self.frame.settings.typed_lines, ("hello all",))


class RealFetchTests(unittest.TestCase):
    """Release 9.3: the address check is really used by a fetch, not only on its own."""

    def test_your_own_computer_is_refused(self):
        import socket

        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        try:
            with self.assertRaises(OSError) as caught:
                link_titles.fetch_title(f"http://127.0.0.1:{server.getsockname()[1]}/")
            self.assertIn("not a public address", str(caught.exception))
            for kind in (link_titles.CheckedHTTP, link_titles.CheckedHTTPS):
                self.assertIs(kind("example.com")._create_connection, link_titles.checked_connection)
        finally:
            server.close()


class TypingNameTests(WindowTestCase):
    """Release 9.5: how often the typing click says the name."""

    def clicks(self, choice):
        self.frame.settings = replace(self.frame.settings, typing_click=True, typing_name=choice)
        conn = self.sign_in()
        before = len(self.speaker.spoken)
        with mock.patch.object(self.frame, "play_sound") as sound:
            for _ in range(3):
                self.frame.typing_click(conn, "#test", "arfy")
            self.frame.typing_click(conn, "#test", "bob")
        return sound.call_count, [s for s in self.speaker.spoken[before:] if s in ("arfy", "bob")]

    def test_every_time(self):
        self.assertEqual(self.clicks("always"), (4, ["arfy", "arfy", "arfy", "bob"]))

    def test_once_a_minute(self):
        self.assertEqual(self.clicks("minute"), (4, ["arfy", "bob"]))

    def test_never(self):
        self.assertEqual(self.clicks("never"), (4, []))

    def test_settings_file(self):
        from simple_irc.settings.settings_store import clean_typing_name

        self.assertEqual(clean_typing_name("minute"), "minute")
        self.assertEqual(clean_typing_name("loud"), "always")
        self.assertEqual(clean_typing_name(3), "always")
