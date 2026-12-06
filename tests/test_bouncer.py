"""Bouncers (release 2.9): network/bouncer.py, with a pretend ZNC and soju.
All of it waits for Bouncers to be ticked in settings."""

import unittest
from unittest import mock

import support  # noqa: F401  (finds the program)
from support import FakeFrame, make_connection, registered

from simple_irc.network.bouncer import NETWORKS_CAP, BouncerNetwork, read_attributes
from simple_irc.network.server_connection import ServerConnection
from test_window import WindowTestCase, settle


def bouncer_conn(on=True, **profile):
    return registered(make_connection(FakeFrame(bouncers=on), **profile))


def texts(conn):
    return [m.text for m in conn.frame.messages]


def spoken(conn):
    return [m.text for m in conn.frame.messages if m.speak]


class PlaybackTests(unittest.TestCase):
    ZNC_BATCH = (
        ":znc.in BATCH +p1 znc.in/playback #test",
        "@batch=p1;time=2026-12-06T08:00:00.000Z :bob!u@h PRIVMSG #test :morning",
        "@batch=p1;time=2026-12-06T08:01:00.000Z :carol!u@h PRIVMSG #test :hi bob",
        ":znc.in BATCH -p1",
    )

    def test_znc_batch_played_back_quietly(self):
        conn = bouncer_conn()
        for line in self.ZNC_BATCH:
            conn.handle_line(line)
        self.assertEqual(spoken(conn), ["2 messages played back in #test."])
        self.assertTrue(any("morning" in text for text in texts(conn)), "still shown")
        self.assertIsNone(conn.replaying)

    def test_off_as_before(self):
        conn = bouncer_conn(on=False)
        for line in self.ZNC_BATCH:
            conn.handle_line(line)
        self.assertNotIn("2 messages played back in #test.", texts(conn))
        self.assertTrue(any("morning" in text for text in spoken(conn)))

    def test_older_znc_markers(self):
        conn = bouncer_conn()
        for line in (
            ":***!znc@znc.in PRIVMSG #test :Buffer Playback...",
            ":bob!u@h PRIVMSG #test :[08:00:00] morning",
            ":***!znc@znc.in PRIVMSG #test :Playback Complete.",
            ":bob!u@h PRIVMSG #test :live now",
        ):
            conn.handle_line(line)
        self.assertEqual(spoken(conn)[0], "1 message played back in #test.")
        self.assertTrue(any("live now" in text for text in spoken(conn)), "new messages are said again")
        self.assertFalse(any("Buffer Playback" in text for text in texts(conn)))


class StatusTests(unittest.TestCase):
    def test_status_as_server_message(self):
        conn = bouncer_conn()
        conn.handle_line(":*status!znc@znc.in PRIVMSG Apple :You have 2 networks")
        conn.handle_line(":*controlpanel!znc@znc.in NOTICE Apple :Done")
        self.assertEqual(spoken(conn), ["*status: You have 2 networks", "*controlpanel: Done"])
        self.assertNotIn("*status", conn.queries)

    def test_off_a_conversation_as_before(self):
        conn = bouncer_conn(on=False)
        conn.handle_line(":*status!znc@znc.in PRIVMSG Apple :You have 2 networks")
        self.assertNotIn("*status: You have 2 networks", texts(conn))

    def test_someone_else_called_status(self):
        conn = bouncer_conn()
        conn.handle_line(":*status!evil@example.com PRIVMSG Apple :hello")
        self.assertNotIn("*status: hello", texts(conn))


class SojuTests(unittest.TestCase):
    def negotiate(self, conn, offered):
        conn.sent.clear()
        conn.caps.start()
        conn.handle_line(f":soju CAP * LS :{offered}")
        requested = next((line for line in conn.sent if line.startswith("CAP REQ")), "")
        names = requested.partition(":")[2]
        if names:
            conn.handle_line(f":soju CAP * ACK :{names}")
        return requested

    def test_asked_for_only_when_ticked(self):
        off = make_connection(FakeFrame())
        self.assertNotIn(NETWORKS_CAP, self.negotiate(off, f"batch {NETWORKS_CAP}"))
        on = make_connection(FakeFrame(bouncers=True))
        self.assertIn(NETWORKS_CAP, self.negotiate(on, f"batch {NETWORKS_CAP}"))
        self.assertIn("CAP END", on.sent)
        self.assertFalse(any(line.startswith("BOUNCER BIND") for line in on.sent))

    def test_a_network_server_binds(self):
        conn = make_connection(FakeFrame(), bouncer_network="7")
        self.negotiate(conn, f"batch {NETWORKS_CAP}")
        self.assertEqual(conn.sent[-2:], ["BOUNCER BIND 7", "CAP END"])

    def test_the_network_list(self):
        conn = make_connection(FakeFrame(bouncers=True))
        self.negotiate(conn, f"batch {NETWORKS_CAP}")
        conn.sent.clear()
        conn.handle_line(":soju 001 Apple :Welcome")
        self.assertIn("BOUNCER LISTNETWORKS", conn.sent)
        for line in (
            ":soju BATCH +n soju.im/bouncer-networks",
            "@batch=n :soju BOUNCER NETWORK 7 name=Libera\\sChat;state=connected;host=irc.libera.chat",
            "@batch=n :soju BOUNCER NETWORK 8 name=OFTC;state=disconnected",
            ":soju BATCH -n",
        ):
            conn.handle_line(line)
        said = texts(conn)[-1]
        self.assertIn("2 networks: Libera Chat (irc.libera.chat, connected); OFTC (not connected)", said)
        self.assertIsNotNone(conn.bouncer.find("libera chat"))
        profile = conn.bouncer.profile_for(conn.bouncer.networks["8"], [conn.profile.name, "Local OFTC"])
        self.assertEqual(profile.bouncer_network, "8")
        self.assertEqual(profile.name, f"{conn.profile.name} OFTC")
        self.assertEqual((profile.server, profile.channels), (conn.profile.server, ""))
        self.assertNotEqual(profile.id, conn.profile.id)
        conn.handle_line(":soju BOUNCER NETWORK 8 *")
        self.assertNotIn("8", conn.bouncer.networks)

    def test_reading_attributes(self):
        self.assertEqual(read_attributes("name=a\\sb\\:c;state="), {"name": "a b;c", "state": ""})


class BouncerCommandTests(WindowTestCase):
    def test_not_a_bouncer(self):
        self.sign_in()
        self.frame.commands.handle("/bouncer")
        settle()
        self.assertIn("has not offered a list of networks", " ".join(self.speaker.spoken))

    def test_adding_a_network(self):
        conn = self.sign_in()
        conn.caps.enabled.add(NETWORKS_CAP)
        conn.bouncer.networks["7"] = BouncerNetwork("7", "Libera")
        with mock.patch.object(ServerConnection, "start"):
            self.frame.commands.handle("/bouncer add libera")
            self.frame.commands.handle("/bouncer add libera")
        settle()
        added = [p for p in self.frame.settings.servers if p.bouncer_network == "7"]
        self.assertEqual(len(added), 1, "added once")
        self.assertEqual(self.saved[-1].servers[-1], added[0])
        self.assertIn("already a server of its own", " ".join(self.speaker.spoken))
        self.frame.commands.handle("/bouncer add nowhere")
        settle()
        self.assertIn("no network called nowhere", " ".join(self.speaker.spoken))


class ShortcutIdsTests(WindowTestCase):
    def test_ids_kept(self):
        # A let-go id is given to the next control that wants one, and the key then
        # reaches that instead (found while making release 2.9).
        shortcuts = self.frame.shortcuts
        self.assertEqual(len(shortcuts.id_refs), len(shortcuts.commands))


if __name__ == "__main__":
    unittest.main()
