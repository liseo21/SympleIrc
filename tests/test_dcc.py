"""File transfers and direct chats (DCC, release 1.2): network/dcc.py, /dcc and
/downloads. Real transfers run between two ends on this computer."""

import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import support
from support import FakeFrame, make_connection, registered

from simple_irc.network import dcc
from simple_irc.settings import dcc_choices
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import settings_from_data
from test_window import WindowTestCase, settle

LOOPBACK = str(int.from_bytes(socket.inet_aton("127.0.0.1"), "big"))
LAN = "3232235777"  # 192.168.1.1


def setUpModule():
    # These tests offer files from 192.168.1.1, as if the server were on the same home
    # network: since release 9.1 that is refused from a server on the internet
    # (test_security_fixes.py checks that).
    patcher = mock.patch.object(dcc, "server_is_private", return_value=True)
    patcher.start()
    unittest.addModuleCleanup(patcher.stop)


def connected(**settings):
    conn = registered(make_connection(FakeFrame(**{"dcc": True, **settings})))
    return conn


def offer(conn, text, nick="bob"):
    conn.handle_line(f":{nick}!u@h PRIVMSG Apple :\x01{text}\x01")


def wait_for(check, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.02)
    return False


class NameTests(unittest.TestCase):
    def test_names_are_made_safe(self):
        for sent, kept in (
            ("report.pdf", "report.pdf"),
            ("../../Windows/evil.exe", "evil.exe"),
            ("C:\\Users\\x\\a.txt", "a.txt"),
            ("CON.txt", "_CON.txt"),
            ("nul", "_nul"),
            ("photo\u202egpj.exe", "photogpj.exe"),  # hides that it is a program
            ('a<b>:c"d|e?f*.txt', "abcdef.txt"),
            ("  .hidden. ", "hidden"),
            (" . ", "file"),
            ("", "file"),
        ):
            with self.subTest(sent):
                self.assertEqual(dcc.safe_name(sent), kept)

    def test_long_names_keep_their_ending(self):
        name = dcc.safe_name("a" * 300 + ".mp3")
        self.assertLessEqual(len(name), dcc.MAX_NAME)
        self.assertTrue(name.endswith(".mp3"))

    def test_nothing_is_replaced(self):
        folder = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA))
        self.assertEqual(dcc.free_path(folder, "a.txt").name, "a.txt")
        (folder / "a.txt").write_text("x")
        (folder / "a (2).txt.part").write_text("x")
        self.assertEqual(dcc.free_path(folder, "a.txt").name, "a (3).txt")

    def test_risky_files_are_named(self):
        self.assertIn(".exe files can run programs", dcc.risky_note("setup.EXE"))
        self.assertEqual(dcc.risky_note("song.mp3"), "")

    def test_sizes_in_words(self):
        self.assertEqual(dcc.size_words(1), "1 byte")
        self.assertEqual(dcc.size_words(800), "800 bytes")
        self.assertEqual(dcc.size_words(2200), "2.1 kilobytes")
        self.assertEqual(dcc.size_words(50 * 1024 * 1024), "50 megabytes")
        self.assertEqual(dcc.size_words(3 * 1024**3), "3.0 gigabytes")

    def test_offers_are_read(self):
        self.assertEqual(dcc.split_offer('"my song.mp3" 1 2 3'), ["my song.mp3", "1", "2", "3"])
        self.assertEqual(dcc.split_offer("a.txt 1 2 3 9"), ["a.txt", "1", "2", "3", "9"])
        self.assertEqual(str(dcc.parse_address(LAN)), "192.168.1.1")
        self.assertEqual(str(dcc.parse_address("2001:db8::1")), "2001:db8::1")
        self.assertIsNone(dcc.parse_address("nonsense"))
        self.assertEqual(dcc.offer_address("192.168.1.1"), LAN)
        self.assertEqual(dcc.offer_address("2001:db8::1"), "2001:db8::1")

    def test_addresses_that_are_refused(self):
        good = dcc.parse_address(LAN)
        self.assertEqual(dcc.address_problem(good, 5000, server_private=True), "")
        self.assertIn("port", dcc.address_problem(good, 80, server_private=True))
        self.assertIn("port", dcc.address_problem(good, 70000, server_private=True))
        for bad in (LOOPBACK, "0", "3758096385", "::1", "fe80::1"):  # this computer, nowhere, multicast
            with self.subTest(bad):
                self.assertNotEqual(dcc.address_problem(dcc.parse_address(bad), 5000), "")


class ChoiceTests(unittest.TestCase):
    """The DCC tab of settings: the folder, the ports and your address."""

    def test_ports(self):
        self.assertEqual(dcc_choices.parse_ports("5000"), (5000, 5000))
        self.assertEqual(dcc_choices.parse_ports(" 5000 - 5010 "), (5000, 5010))
        for wrong in ("", "80", "5010-5000", "5000-9000", "a-b", "5000-", "70000"):
            with self.subTest(wrong):
                self.assertIsNone(dcc_choices.parse_ports(wrong))
        self.assertEqual(dcc_choices.ports_problem(""), "")
        self.assertIn("such as 5000-5010", dcc_choices.ports_problem("lots"))

    def test_folder_and_address(self):
        self.assertEqual(dcc_choices.folder_problem("C:\\Files"), "")
        self.assertIn("this computer", dcc_choices.folder_problem("\\\\pc\\share"))
        self.assertIn("full path", dcc_choices.folder_problem("Files"))
        self.assertEqual(dcc_choices.address_problem("203.0.113.7"), "")
        self.assertEqual(dcc_choices.address_problem("2001:db8::7"), "")
        self.assertIn("four numbers", dcc_choices.address_problem("my house"))
        self.assertIn("not one", dcc_choices.address_problem("::1"))

    def test_the_settings_file_is_checked(self):
        good = settings_from_data(
            {"dcc_folder": "C:\\Files", "dcc_ports": "5000 - 5010", "dcc_address": "8.8.8.8"}
        )
        self.assertEqual(
            (good.dcc_folder, good.dcc_ports, good.dcc_address), ("C:\\Files", "5000-5010", "8.8.8.8")
        )
        bad = settings_from_data({"dcc_folder": "\\\\pc\\x", "dcc_ports": "21", "dcc_address": 7})
        self.assertEqual((bad.dcc_folder, bad.dcc_ports, bad.dcc_address), ("", "", ""))

    def test_your_chosen_address(self):
        conn = connected(dcc_address="198.51.100.4")
        writer = mock.Mock()
        writer.get_extra_info.return_value = ("192.168.1.5", 50000)
        conn.writer = writer
        self.assertEqual(conn.dcc.listen_address(), ("192.168.1.5", "198.51.100.4"))

    def test_your_chosen_folder(self):
        self.assertEqual(dcc.downloads_folder("D:\\Mine"), Path("D:\\Mine"))
        self.assertEqual(dcc.downloads_folder().parts[-2:], ("Downloads", "SimpleIRC"))


class OfferTests(unittest.TestCase):
    def test_off_unless_switched_on(self):
        conn = registered(make_connection())
        offer(conn, f"DCC SEND report.pdf {LAN} 5000 2000")
        self.assertIn("are off", conn.frame.last().text)
        self.assertFalse(conn.frame.last().speak, "a stranger cannot make it talk")
        self.assertEqual(conn.dcc.listing(), [])
        self.assertEqual(conn.sent, [], "nothing tells them you are there")

    def test_never_through_a_proxy(self):
        conn = registered(make_connection(FakeFrame(dcc=True), proxy="tor"))
        offer(conn, f"DCC SEND report.pdf {LAN} 5000 2000")
        self.assertIn("real address", conn.frame.last().text)
        self.assertEqual(conn.dcc.listing(), [])
        conn.commands.handle("dcc", "send bob C:\\x.txt")
        self.assertIn("real address", conn.frame.last().text)

    def test_an_offer_is_said_and_waits(self):
        conn = connected()
        offer(conn, f'DCC SEND "my report.pdf" {LAN} 5000 2200')
        said = conn.frame.last()
        self.assertEqual(
            said.text,
            "bob offers you a file: my report.pdf, 2.1 kilobytes. "
            "Control+Shift+Y or /dcc accept takes it, /dcc close turns it down.",
        )
        self.assertTrue(said.speak)
        self.assertEqual(said.sound, "dcc")
        self.assertEqual(
            conn.dcc.listing(), ["1, bob offers my report.pdf, 2.1 kilobytes. /dcc accept 1 takes it"]
        )
        self.assertEqual(conn.sent, [], "nothing is taken without you")

    def test_programs_are_named(self):
        conn = connected()
        offer(conn, f"DCC SEND setup.exe {LAN} 5000 2000")
        self.assertIn("Careful: .exe files can run programs", conn.frame.last().text)

    def test_odd_offers_are_turned_down(self):
        conn = connected()
        for text, said in (
            (f"DCC SEND a.txt {LOOPBACK} 5000 10", "not one the program connects to"),
            (f"DCC SEND a.txt {LAN} 21 10", "port"),
            (f"DCC SEND a.txt {LAN} 5000 0", "no size"),
            ("DCC SEND a.txt x y z", "makes no sense"),
            ("DCC RESUME a.txt 5000 10", "a file you are not offering them"),
            ("DCC ACCEPT a.txt 5000 10", "did not ask about"),
            ("DCC FLY a.txt 5000 10", "does not understand"),
        ):
            with self.subTest(text):
                offer(conn, text)
                self.assertIn(said, conn.frame.last().text)
                self.assertFalse(conn.frame.last().speak)
        self.assertEqual(conn.dcc.listing(), [])

    def test_a_flood_of_offers_is_not_all_spoken(self):
        conn = connected()
        for n in range(5):
            offer(conn, f"DCC SEND a{n}.txt {LAN} 5000 10")
        self.assertEqual([m.speak for m in conn.frame.messages], [True, True, True, False, False])

    def test_old_offers_are_forgotten(self):
        conn = connected()
        offer(conn, f"DCC SEND a.txt {LAN} 5000 10")
        with mock.patch("time.time", return_value=time.time() + dcc.OFFER_WAIT + 1):
            self.assertEqual(conn.dcc.listing(), ["1, a.txt with bob, closed"])
            conn.commands.handle("dcc", "accept")
        self.assertEqual(conn.frame.last().text, "There is no offer waiting.")

    def test_turning_one_down(self):
        conn = connected()
        offer(conn, f"DCC SEND a.txt {LAN} 5000 10")
        offer(conn, f"DCC CHAT chat {LAN} 5001", nick="carol")
        conn.commands.handle("dcc", "close bob")
        self.assertEqual(conn.sent, ["NOTICE bob :\x01DCC REJECT SEND a.txt\x01"])
        self.assertEqual(conn.frame.last().text, "Turned down a.txt from bob.")
        conn.commands.handle("dcc", "decline")
        self.assertEqual(conn.sent[-1], "NOTICE carol :\x01DCC REJECT CHAT chat\x01")
        conn.commands.handle("dcc", "close")
        self.assertEqual(conn.frame.last().text, "Nothing is going on.")

    def test_nothing_to_accept(self):
        conn = connected()
        conn.commands.handle("dcc", "accept")
        self.assertEqual(conn.frame.last().text, "There is no offer waiting.")
        conn.commands.handle("dcc", "accept carol")
        self.assertEqual(conn.frame.last().text, "There is no offer from carol waiting.")

    def test_listing(self):
        conn = connected()
        conn.commands.handle("dcc", "")
        self.assertEqual(conn.frame.last().text, "No file transfers or direct chats.")
        conn = registered(make_connection())
        conn.commands.handle("dcc", "")
        self.assertIn("off in settings", conn.frame.last().text)

    def test_when_you_offer(self):
        conn = connected()
        conn.commands.handle("dcc", "send")
        self.assertIn("Usage: /dcc send", conn.frame.last().text)
        conn.commands.handle("dcc", "send bob")
        self.assertEqual(conn.frame.file_prompt, "Choose a file to send to bob")
        self.assertEqual(conn.sent, [], "you changed your mind")
        conn.commands.handle("dcc", "send bob C:\\not\\there.txt")
        self.assertIn("There is no file called", conn.frame.last().text)
        conn.commands.handle("dcc", "chat #test")
        self.assertIn("Usage: /dcc chat", conn.frame.last().text)
        conn.commands.handle("dcc", "banana")
        self.assertIn("Usage: /dcc", conn.frame.last().text)

    def test_off_when_you_offer(self):
        conn = registered(make_connection())
        conn.commands.handle("dcc", "chat bob")
        self.assertEqual(conn.frame.last().text, dcc.TURN_ON)

    def test_they_turned_yours_down(self):
        conn = connected()
        transfer = conn.dcc.new(dcc.SEND, "bob", name="a.txt", size=3, state=dcc.WAITING)
        conn.handle_line(":bob!u@h NOTICE Apple :\x01DCC REJECT SEND a.txt\x01")
        self.assertEqual(transfer.state, dcc.CLOSED)
        self.assertEqual(conn.frame.last().text, "bob turned down a.txt.")

    def test_your_address_from_the_server(self):
        conn = registered(make_connection())
        conn.handle_line(":Apple!u@203.0.113.9 JOIN #more")
        self.assertEqual(conn.own_host, "203.0.113.9")
        writer = mock.Mock()
        writer.get_extra_info.return_value = ("192.168.1.5", 50000)
        conn.writer = writer
        self.assertEqual(conn.dcc.listen_address(), ("192.168.1.5", "192.168.1.5"), "not a public address")
        conn.own_host = "8.8.8.8"
        self.assertEqual(conn.dcc.listen_address(), ("192.168.1.5", "8.8.8.8"))
        conn.own_host = "user/apple"  # a cloak
        self.assertEqual(conn.dcc.listen_address(), ("192.168.1.5", "192.168.1.5"))

    def test_keys_and_commands(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+F"], "/dcc send ...")
        self.assertEqual(keys["Ctrl+Shift+Y"], "/dcc accept")
        self.assertEqual(keys["F12"], "/dcc")
        self.assertIn("downloads", support.typed_command_names())

    def test_scripts_cannot_use_it(self):
        conn = connected()
        conn.commands.handle("ctcp", "bob dcc send x 1 2 3")
        self.assertEqual(conn.sent, [])


class TransferTestCase(unittest.TestCase):
    """Real transfers, between two ends on this computer."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="downloads-", dir=support.TEST_APPDATA))
        for patcher in (
            mock.patch.object(dcc, "ALLOW_LOOPBACK", True),
            mock.patch.object(dcc, "downloads_folder", return_value=self.folder),
            mock.patch.object(dcc.Dcc, "listen_address", return_value=("127.0.0.1", "127.0.0.1")),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.conn = connected()

    def finish(self, transfer):
        assert transfer.job is not None
        transfer.job.result(timeout=10)

    def sent_offer(self):
        self.assertTrue(wait_for(lambda: any("\x01DCC " in line for line in self.conn.sent)))
        line = next(line for line in self.conn.sent if "\x01DCC " in line)
        return dcc.split_offer(line.split("\x01")[1].split(" ", 2)[2])


def serve(data, acks):
    """A sender, as another program would be: offers data and keeps the confirmations."""
    listener = socket.create_server(("127.0.0.1", 0))

    def run():
        client, _ = listener.accept()
        with client:
            client.sendall(data)
            got = b""
            while len(got) < 4 or struct.unpack("!I", got[-4:])[0] < len(data):
                more = client.recv(4096)
                if not more:
                    break
                got += more
            acks.append(struct.unpack("!I", got[-4:])[0] if len(got) >= 4 else 0)
        listener.close()

    threading.Thread(target=run, daemon=True).start()
    return listener.getsockname()[1]


def take(port, size, received):
    """A receiver, as another program would be: connects, takes the file, confirms it."""

    def run():
        with socket.create_connection(("127.0.0.1", port)) as server:
            got = b""
            while len(got) < size:
                more = server.recv(65536)
                if not more:
                    break
                got += more
                server.sendall(struct.pack("!I", len(got)))
            received.append(got)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


class ReceivingTests(TransferTestCase):
    def test_a_file_arrives(self):
        data = os.urandom(300_000)
        acks = []
        port = serve(data, acks)
        offer(self.conn, f"DCC SEND ../secret/notes.txt {LOOPBACK} {port} {len(data)}")
        self.conn.commands.handle("dcc", "accept")
        self.assertEqual(
            self.conn.frame.last().text, "Receiving notes.txt from bob. /dcc says how far it has got."
        )
        transfer = self.conn.dcc.transfers[-1]
        self.finish(transfer)
        saved = self.folder / "notes.txt"
        self.assertEqual(saved.read_bytes(), data)
        self.assertTrue(wait_for(lambda: acks == [len(data)]), "it said all of it arrived")
        self.assertEqual(transfer.state, dcc.DONE)
        self.assertIn("Received notes.txt from bob, 293 kilobytes.", self.conn.frame.last().text)
        self.assertEqual(list(self.folder.glob("*.part")), [])
        if sys.platform == "darwin":
            mark = subprocess.check_output(
                ["/usr/bin/xattr", "-p", "com.apple.quarantine", str(saved)], text=True
            )
            self.assertIn(";SimpleIRC;", mark)
        elif sys.platform == "win32":
            with open(str(saved) + ":Zone.Identifier", encoding="ascii") as mark:
                self.assertIn("ZoneId=3", mark.read())

    def test_a_file_that_stops_short_keeps_its_part(self):
        acks = []
        port = serve(b"only this", acks)
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} {port} 1000")
        self.conn.commands.handle("dcc", "accept 1")
        transfer = self.conn.dcc.transfers[-1]
        self.finish(transfer)
        self.assertEqual(transfer.state, dcc.FAILED)
        self.assertIn("stopped sending at 0 percent", self.conn.frame.last().text)
        self.assertIn("The 0 percent received is kept", self.conn.frame.last().text)
        self.assertFalse((self.folder / "a.txt").exists(), "never under its real name until it is all here")
        self.assertEqual((self.folder / "a.txt.part").read_bytes(), b"only this")
        self.assertIn("a.txt from bob, stopped at 0 percent", self.conn.dcc.listing()[-1])

    def test_nothing_arrived_leaves_nothing(self):
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        threading.Thread(target=lambda: listener.accept()[0].close(), daemon=True).start()
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} {listener.getsockname()[1]} 1000")
        self.conn.commands.handle("dcc", "accept 1")
        self.finish(self.conn.dcc.transfers[-1])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_a_passive_offer(self):
        # They cannot be connected to, so you listen and tell them where.
        data = b"hello there" * 100
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} 0 {len(data)} 77")
        self.conn.commands.handle("dcc", "accept bob")
        name, address, port, size, token = self.sent_offer()
        self.assertEqual((name, address, size, token), ("a.txt", LOOPBACK, str(len(data)), "77"))
        with socket.create_connection(("127.0.0.1", int(port))) as sender:
            sender.sendall(data)
            transfer = self.conn.dcc.transfers[-1]
            self.finish(transfer)
        self.assertEqual((self.folder / "a.txt").read_bytes(), data)

    def test_stopping_it(self):
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} {listener.getsockname()[1]} 1000")
        self.conn.commands.handle("dcc", "accept")
        transfer = self.conn.dcc.transfers[-1]
        client, _ = listener.accept()
        self.addCleanup(client.close)
        client.sendall(b"x" * 10)
        self.assertTrue(wait_for(lambda: transfer.done == 10))
        self.conn.commands.handle("dcc", "close 1")
        self.assertEqual(
            self.conn.frame.last().text,
            "Stopped a.txt at 1 percent. The part is kept: if bob offers it again, it carries on from there. "
            "/dcc close 1 deletes it.",
        )
        self.assertTrue(wait_for(lambda: transfer.job is not None and transfer.job.done()))
        self.assertTrue(wait_for(lambda: transfer.kept))
        self.assertEqual((self.folder / "a.txt.part").read_bytes(), b"x" * 10)
        self.conn.commands.handle("dcc", "close 1")
        self.assertEqual(self.conn.frame.last().text, "Deleted the 1 percent of a.txt you had from bob.")
        self.assertEqual(list(self.folder.iterdir()), [], "the part and its note are gone")


class SendingTests(TransferTestCase):
    def test_a_file_is_sent(self):
        data = os.urandom(200_000)
        path = self.folder / "my photo.jpg"
        path.write_bytes(data)
        self.conn.commands.handle("dcc", f"send bob {path}")
        self.assertEqual(
            self.conn.frame.texts()[0],
            "Offering my photo.jpg, 195 kilobytes, to bob. Waiting for them to take it.",
        )
        name, address, port, size = self.sent_offer()
        self.assertEqual((name, address, size), ("my photo.jpg", LOOPBACK, str(len(data))))
        self.assertTrue(self.conn.sent[0].startswith('PRIVMSG bob :\x01DCC SEND "my photo.jpg" '))
        received = []
        thread = take(int(port), len(data), received)
        transfer = self.conn.dcc.transfers[-1]
        self.finish(transfer)
        thread.join(10)
        self.assertEqual(received, [data])
        self.assertEqual(transfer.state, dcc.DONE)
        self.assertEqual(self.conn.frame.last().text, "Sent my photo.jpg to bob.")

    def test_choosing_the_file(self):
        path = self.folder / "a.txt"
        path.write_bytes(b"abc")
        self.conn.frame.chosen_file = str(path)
        self.conn.channel = "bob"  # talking privately
        self.conn.commands.handle("dcc", "send")
        self.assertEqual(self.conn.frame.file_prompt, "Choose a file to send to bob")
        self.sent_offer()
        self.conn.commands.handle("dcc", "close")
        job = self.conn.dcc.transfers[-1].job
        self.assertTrue(job is not None and wait_for(job.done))

    def test_the_ports_you_chose(self):
        taken = socket.create_server(("127.0.0.1", 0))  # the first port is in use
        self.addCleanup(taken.close)
        first = taken.getsockname()[1]
        path = self.folder / "a.txt"
        path.write_bytes(b"abc")
        self.conn.frame.settings = replace(self.conn.frame.settings, dcc_ports=f"{first}-{first + 1}")
        self.conn.commands.handle("dcc", f"send bob {path}")
        _, _, port, _ = self.sent_offer()
        self.assertEqual(int(port), first + 1)
        received = []
        take(int(port), 3, received).join(10)
        self.finish(self.conn.dcc.transfers[-1])
        self.assertEqual(received, [b"abc"])

    def test_every_port_you_chose_is_in_use(self):
        taken = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(taken.close)
        port = taken.getsockname()[1]
        path = self.folder / "a.txt"
        path.write_bytes(b"abc")
        self.conn.frame.settings = replace(self.conn.frame.settings, dcc_ports=str(port))
        self.conn.commands.handle("dcc", f"send bob {path}")
        self.finish(self.conn.dcc.transfers[-1])
        self.assertIn(
            f"port {port} is in use. Choose other ports on the DCC tab", self.conn.frame.last().text
        )

    def test_nobody_comes(self):
        path = self.folder / "a.txt"
        path.write_bytes(b"abc")
        with mock.patch.object(dcc, "LISTEN_WAIT", 0.2):
            self.conn.commands.handle("dcc", f"send bob {path}")
            transfer = self.conn.dcc.transfers[-1]
            self.finish(transfer)
        self.assertEqual(transfer.state, dcc.FAILED)
        self.assertIn("bob did not connect", self.conn.frame.last().text)
        self.assertIn("router", self.conn.frame.last().text)


def take_from(port, start, size, received):
    """A receiver carrying on from start, as another program would: confirms how
    much of the whole file it has."""

    def run():
        with socket.create_connection(("127.0.0.1", port)) as server:
            got = b""
            while start + len(got) < size:
                more = server.recv(65536)
                if not more:
                    break
                got += more
                server.sendall(struct.pack("!I", start + len(got)))
            received.append(got)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


class ResumeTests(TransferTestCase):
    """Carrying on with a file that stopped part way (release 1.7)."""

    def part(self, data, have, nick="bob", name="a.txt"):
        (self.folder / (name + ".part")).write_bytes(data[:have])
        dcc.write_note(self.folder / name, nick, name, len(data))

    def resumes(self):
        return [line for line in self.conn.sent if "\x01DCC RESUME " in line]

    def test_carrying_on(self):
        data = os.urandom(200_000)
        self.part(data, 50_000)
        acks = []
        port = serve(data[50_000:], acks)
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} {port} {len(data)}")
        self.assertIn("bob offers a.txt again. You have 25 percent of it.", self.conn.frame.last().text)
        self.assertIn("again, and you have 25 percent. /dcc accept 1 carries on", self.conn.dcc.listing()[0])
        self.conn.commands.handle("dcc", "accept")
        self.assertEqual(self.conn.frame.last().text, "Carrying on with a.txt from bob, from 25 percent.")
        self.assertEqual(self.resumes(), [f"PRIVMSG bob :\x01DCC RESUME a.txt {port} 50000\x01"])
        offer(self.conn, f"DCC ACCEPT a.txt {port} 50000")
        transfer = self.conn.dcc.transfers[-1]
        self.finish(transfer)
        self.assertEqual(transfer.state, dcc.DONE)
        self.assertEqual((self.folder / "a.txt").read_bytes(), data)
        # Confirmations count the whole file, not just what came this time: past 150,000.
        self.assertTrue(wait_for(lambda: bool(acks) and acks[0] > len(data) - 50_000), str(acks))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["a.txt"], "the part and its note are gone")

    def test_a_passive_offer_carries_on(self):
        data = b"0123456789" * 1000
        self.part(data, 4000)
        offer(self.conn, f"DCC SEND a.txt {LOOPBACK} 0 {len(data)} 77")
        self.conn.commands.handle("dcc", "accept")
        self.assertEqual(self.resumes(), ["PRIVMSG bob :\x01DCC RESUME a.txt 0 4000 77\x01"])
        offer(self.conn, "DCC ACCEPT a.txt 0 4000 77")
        self.assertTrue(wait_for(lambda: any("DCC SEND " in line for line in self.conn.sent)))
        line = next(line for line in self.conn.sent if "DCC SEND " in line)
        _, _, port, _, token = dcc.split_offer(line.split("")[1].split(" ", 2)[2])
        self.assertEqual(token, "77")
        with socket.create_connection(("127.0.0.1", int(port))) as sender:
            sender.sendall(data[4000:])
            self.finish(self.conn.dcc.transfers[-1])
        self.assertEqual((self.folder / "a.txt").read_bytes(), data)

    def test_no_answer_starts_again(self):
        data = os.urandom(10_000)
        self.part(data, 3_000)
        port = serve(data, [])
        with mock.patch.object(dcc, "RESUME_WAIT", 0.2):
            offer(self.conn, f"DCC SEND a.txt {LOOPBACK} {port} {len(data)}")
            self.conn.commands.handle("dcc", "accept")
            self.finish(self.conn.dcc.transfers[-1])
        self.assertEqual((self.folder / "a.txt").read_bytes(), data)
        self.assertTrue(any("starts from the beginning" in text for text in self.conn.frame.texts()))

    def test_only_the_same_file_from_the_same_person(self):
        data = os.urandom(1000)
        self.part(data, 500)
        for text, nick in (
            (f"DCC SEND a.txt {LAN} 5000 999", "bob"),  # another size
            (f"DCC SEND b.txt {LAN} 5000 1000", "bob"),  # another name
            (f"DCC SEND a.txt {LAN} 5000 1000", "eve"),  # someone else
        ):
            with self.subTest(text, nick=nick):
                offer(self.conn, text, nick=nick)
                self.assertNotIn("again", self.conn.frame.last().text)
                self.assertEqual(self.conn.dcc.transfers[-1].resume_from, 0)
        offer(self.conn, f"DCC SEND a.txt {LAN} 5000 1000", nick="BOB")
        self.assertIn("again", self.conn.frame.last().text, "nicknames match in any case")

    def test_a_part_that_changed_starts_again(self):
        data = os.urandom(1000)
        self.part(data, 500)
        offer(self.conn, f"DCC SEND a.txt {LAN} 5000 1000")
        (self.folder / "a.txt.part").write_bytes(b"x")
        with mock.patch.object(dcc.Dcc, "run"):
            self.conn.commands.handle("dcc", "accept")
        self.assertEqual(self.resumes(), [])
        self.assertTrue(self.conn.frame.last().text.startswith("Receiving a.txt"))
        self.assertEqual(self.conn.dcc.transfers[-1].path, self.folder / "a (2).txt")

    def test_sending_carries_on(self):
        data = os.urandom(100_000)
        path = self.folder / "photo.jpg"
        path.write_bytes(data)
        self.conn.commands.handle("dcc", f"send bob {path}")
        _, _, port, _ = self.sent_offer()
        offer(self.conn, f"DCC RESUME photo.jpg {port} 60000")
        self.assertIn(f"PRIVMSG bob :\x01DCC ACCEPT photo.jpg {port} 60000\x01", self.conn.sent)
        received = []
        take_from(int(port), 60_000, len(data), received).join(10)
        transfer = self.conn.dcc.transfers[-1]
        self.finish(transfer)
        self.assertEqual(received, [data[60_000:]])
        self.assertEqual(transfer.state, dcc.DONE)

    def test_a_resume_past_the_end_is_refused(self):
        path = self.folder / "photo.jpg"
        path.write_bytes(b"abc")
        self.conn.commands.handle("dcc", f"send bob {path}")
        _, _, port, _ = self.sent_offer()
        for position in ("3", "0", "-1", "99"):
            offer(self.conn, f"DCC RESUME photo.jpg {port} {position}")
        offer(self.conn, f"DCC RESUME photo.jpg {port} 1", nick="eve")
        self.assertFalse(any("ACCEPT" in line for line in self.conn.sent))
        self.assertIn("past its end", self.conn.frame.texts()[-2])
        self.conn.commands.handle("dcc", "close")

    def test_old_parts_are_tidied(self):
        self.part(b"abcdef", 3, name="old.txt")
        self.part(b"abcdef", 3, name="new.txt")
        (self.folder / "theirs.txt.part").write_bytes(b"another program's")
        dcc.write_note(self.folder / "gone.txt", "bob", "gone.txt", 10)  # its part is gone
        week_ago = time.time() - 8 * 24 * 60 * 60
        os.utime(self.folder / "old.txt.part", (week_ago, week_ago))
        os.utime(self.folder / "theirs.txt.part", (week_ago, week_ago))
        self.assertEqual(dcc.tidy_parts(self.folder), ["old.txt"])
        self.assertEqual(
            sorted(p.name for p in self.folder.iterdir()),
            ["new.txt.part", "new.txt.part.json", "theirs.txt.part"],
        )

    def test_a_damaged_note_is_ignored(self):
        (self.folder / "a.txt.part").write_bytes(b"abc")
        (self.folder / "a.txt.part.json").write_text("not json", encoding="utf-8")
        offer(self.conn, f"DCC SEND a.txt {LAN} 5000 1000")
        self.assertNotIn("again", self.conn.frame.last().text)


class StartupTidyTests(WindowTestCase):
    settings_changes = {"dcc": True}

    def test_old_parts_are_said(self):
        folder = Path(tempfile.mkdtemp(prefix="downloads-", dir=support.TEST_APPDATA))
        (folder / "old.txt.part").write_bytes(b"abc")
        dcc.write_note(folder / "old.txt", "bob", "old.txt", 10)
        week_ago = time.time() - 8 * 24 * 60 * 60
        os.utime(folder / "old.txt.part", (week_ago, week_ago))
        with mock.patch.object(dcc, "downloads_folder", return_value=folder):
            self.frame.tidy_parts()
        settle()
        self.assertEqual(
            self.lines()[-1].split(" ", 1)[-1],
            "Deleted the parts of 1 file that stopped arriving more than 7 days ago: old.txt.",
        )
        self.assertEqual(list(folder.iterdir()), [])


class ChatTests(TransferTestCase):
    def test_a_direct_chat(self):
        conn = self.conn
        conn.commands.handle("dcc", "chat bob")
        _, address, port = self.sent_offer()
        self.assertEqual(address, LOOPBACK)
        with socket.create_connection(("127.0.0.1", int(port))) as bob:
            self.assertTrue(wait_for(lambda: "=bob" in conn.queries))
            bob.sendall(b"hi there\r\n\x01ACTION waves\x01\n")
            self.assertTrue(wait_for(lambda: conn.frame.last().text == "Direct chat from * bob waves"))
            heard = [m for m in conn.frame.messages if m.text.startswith("Direct chat from")]
            self.assertEqual(heard[0].text, "Direct chat from bob: hi there")
            self.assertEqual(heard[0].place, "=bob")
            self.assertTrue(heard[0].speak)
            conn.send_chat("=bob", "hello")
            conn.send_chat("=bob", "smiles", action=True)
            bob.settimeout(5)
            got = b""
            while got.count(b"\n") < 2:
                got += bob.recv(100)
            self.assertEqual(got, b"hello\n\x01ACTION smiles\x01\n")
            self.assertEqual(
                conn.sent, [line for line in conn.sent if "DCC CHAT" in line], "nothing via the server"
            )
            conn.close_query("=bob")
            self.assertEqual(bob.recv(100), b"", "closing the conversation ends it")
        self.assertEqual(conn.dcc.transfers[-1].state, dcc.CLOSED)

    def test_accepting_one(self):
        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        offer(self.conn, f"DCC CHAT chat {LOOPBACK} {listener.getsockname()[1]}")
        self.assertIn("offers to chat with you directly", self.conn.frame.last().text)
        self.conn.commands.handle("dcc", "chat bob")  # the same as accepting it
        client, _ = listener.accept()
        with client:
            client.sendall(b"yo\n")
            self.assertTrue(wait_for(lambda: self.conn.frame.last().text == "Direct chat from bob: yo"))
        self.assertTrue(wait_for(lambda: self.conn.frame.last().text == "bob ended the direct chat."))

    def test_your_typing_is_shown_even_with_echo(self):
        conn = self.conn
        with mock.patch.object(conn, "echoing", return_value=True):
            conn.show_own("You to bob, directly: hi", "=bob")
        self.assertEqual(conn.frame.last().text, "You to bob, directly: hi")

    def test_a_flood_of_lines_is_left_out(self):
        conn = self.conn
        conn.commands.handle("dcc", "chat bob")
        _, _, port = self.sent_offer()
        with socket.create_connection(("127.0.0.1", int(port))) as bob:
            self.assertTrue(wait_for(lambda: "=bob" in conn.queries))
            bob.sendall(b"".join(b"line %d\n" % n for n in range(200)) + b"last\n")
            self.assertTrue(wait_for(lambda: any("too fast" in m.text for m in conn.frame.messages)))
            heard = [m for m in conn.frame.messages if m.text.startswith("Direct chat from")]
            self.assertLess(len(heard), 200)
            self.assertEqual(sum("too fast" in m.text for m in conn.frame.messages), 1, "said once")

    def test_no_chat_open(self):
        self.conn.send_chat("=carol", "hi")
        self.assertIn("is not open", self.conn.frame.last().text)
        self.assertEqual(self.conn.sent, [])


if __name__ == "__main__":
    unittest.main()
