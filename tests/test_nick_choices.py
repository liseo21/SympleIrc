"""When your nickname is taken, channel passwords, and commands on connecting
(release 2.3)."""

import unittest
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)
from support import make_connection, registered

from simple_irc.network.sasl_login import SignInStage
from simple_irc.protocol.irc_protocol import channels_text, parse_channel_keys
from simple_irc.settings.settings_store import ServerProfile, clean_profile, validate_profile
from test_window import WindowTestCase, settle

GOOD = {"name": "Mine", "server": "irc.mine.net", "port": "6697", "nick": "Apple"}


def check(**boxes):
    return validate_profile({**GOOD, **boxes}, [])


class ChannelTextTests(unittest.TestCase):
    def test_reading_passwords(self):
        self.assertEqual(
            parse_channel_keys("#linux, #secret hunter2,python"),
            [("#linux", ""), ("#secret", "hunter2"), ("#python", "")],
        )
        self.assertEqual(parse_channel_keys("#a #b"), [("#a", ""), ("#b", "")], "two names")
        self.assertEqual(parse_channel_keys("#a, #A pw"), [("#a", "")], "listed once")
        self.assertEqual(parse_channel_keys(" , "), [])

    def test_writing_them(self):
        self.assertEqual(channels_text([("#linux", ""), ("#secret", "pw")]), "#linux, #secret pw")

    def test_the_server_window_keeps_them(self):
        profile, problem, _box = check(channels="#secret  pw ,  open")
        self.assertIsNone(problem)
        assert profile is not None
        self.assertEqual(profile.channels, "#secret pw, #open")


class CheckingTests(unittest.TestCase):
    def test_second_choice_nicknames(self):
        profile, _problem, _box = check(alt_nicks="Apple_ Apple2,  Pear")
        assert profile is not None
        self.assertEqual(profile.alt_nicks, "Apple_, Apple2, Pear")
        _profile, problem, box = check(alt_nicks="Apple_, 2fast")
        self.assertEqual(box, "alt_nicks")
        self.assertIn("2fast", problem or "")
        _profile, problem, box = check(alt_nicks="a1 a2 a3 a4 a5 a6")
        self.assertEqual(box, "alt_nicks")

    def test_commands_for_after_connecting(self):
        profile, _problem, _box = check(connect_commands="\n /msg ChanServ invite #a \n\n/mode Apple +i\n")
        assert profile is not None
        self.assertEqual(profile.connect_commands, "/msg ChanServ invite #a\n/mode Apple +i")
        _profile, problem, box = check(connect_commands="/msg a b\nhello")
        self.assertEqual(box, "connect_commands")
        self.assertIn("hello", problem or "")
        _profile, problem, box = check(connect_commands="\n".join(["/away"] * 21))
        self.assertEqual(box, "connect_commands")

    def test_regain_is_off_at_first(self):
        self.assertFalse(ServerProfile().regain)
        self.assertEqual((ServerProfile().alt_nicks, ServerProfile().connect_commands), ("", ""))

    def test_loading_from_the_file(self):
        raw = {
            "server": "irc.mine.net",
            "channels": "#secret pw, #open",
            "alt_nicks": "Apple_, 2bad, Apple2",
            "regain": True,
            "connect_commands": "/msg ChanServ invite #a\nnot a command\n/mode Apple +i",
        }
        profile = clean_profile(raw, set(), set())
        assert profile is not None
        self.assertEqual(profile.channels, "#secret pw, #open")
        self.assertEqual(profile.alt_nicks, "Apple_, Apple2")
        self.assertTrue(profile.regain)
        self.assertEqual(profile.connect_commands, "/msg ChanServ invite #a\n/mode Apple +i")


class NickTakenTests(unittest.TestCase):
    def test_second_choices_come_first(self):
        conn = make_connection(alt_nicks="Pear, Plum")
        for expected in ("Pear", "Plum", "Plum_"):
            conn.handle_line(f":srv 433 * {conn.nick} :Nickname is already in use")
            self.assertEqual(conn.sent[-1], "NICK " + expected)
        self.assertIn("That nickname is taken. Trying Pear.", [m.text for m in conn.frame.messages])

    def test_without_second_choices_it_is_as_before(self):
        conn = make_connection()
        conn.handle_line(":srv 433 * Apple :Nickname is already in use")
        self.assertEqual(conn.sent[-1], "NICK Apple_")

    def welcomed_as(self, nick, **profile):
        signed_in = profile.pop("signed_in", True)
        conn = make_connection(**profile)
        conn.sign_in.signed_in = signed_in
        conn.handle_line(f":srv 001 {nick} :Welcome")
        return conn

    def test_regain(self):
        conn = self.welcomed_as("Apple_", regain=True, password="pw")
        self.assertIn("PRIVMSG NickServ :REGAIN Apple pw", conn.sent)
        said = [m.text for m in conn.frame.messages]
        self.assertIn(
            "Someone has your nickname Apple, so you are Apple_ for now. Asked NickServ to give it back.",
            said,
        )
        self.assertNotIn("pw", " ".join(said))

    def test_no_regain(self):
        for nick, profile in (
            ("Apple_", {"password": "pw"}),  # switched off
            ("Apple_", {"regain": True}),  # no password
            ("apple", {"regain": True, "password": "pw"}),  # you have it
        ):
            with self.subTest(profile):
                conn = self.welcomed_as(nick, **profile)
                self.assertFalse([line for line in conn.sent if "REGAIN" in line])

    def test_no_regain_without_signing_in(self):
        conn = self.welcomed_as("Apple_", signed_in=False, regain=True, password="pw")
        self.assertFalse([line for line in conn.sent if "REGAIN" in line])
        self.assertIn("did not sign you in", conn.frame.messages[-1].text)

    def test_signing_in_is_noted(self):
        conn = make_connection(password="pw")
        self.assertFalse(conn.sign_in.signed_in)
        conn.sign_in.stage = SignInStage.AUTHENTICATING
        conn.sign_in.on_result("903", ("Apple", "You are now logged in"))
        self.assertTrue(conn.sign_in.signed_in)
        conn.sign_in.start()
        self.assertFalse(conn.sign_in.signed_in, "each connection signs in again")


class OnConnectingTests(unittest.TestCase):
    def test_commands_then_channels(self):
        conn = make_connection(
            connect_commands="/msg ChanServ invite #secret\n/reconnect\n/mode Apple +i",
            channels="#secret pw, #open",
        )
        conn.rejoin = ["#secret", "#open"]
        conn.channel_keys = conn.saved_keys()
        conn.handle_line(":srv 001 Apple :Welcome")
        sent = [line for line in conn.sent if not line.startswith("CAP")]
        self.assertEqual(
            sent,
            ["PRIVMSG ChanServ :invite #secret", "MODE Apple +i", "JOIN #secret pw", "JOIN #open"],
        )
        said = " ".join(m.text for m in conn.frame.messages)
        self.assertIn("Not sent after connecting: /reconnect.", said)

    def test_joining_with_a_password_offers_to_save_it(self):
        conn = registered(make_connection())
        conn.handle_command("join", "#secret pw")
        self.assertEqual(conn.sent, ["JOIN #secret pw"])
        self.assertEqual(conn.channel_keys, {"#secret": "pw"}, "for joining again after a drop")
        conn.handle_line(":Apple!u@h JOIN #secret")
        self.assertEqual(getattr(conn.frame, "offered_keys", []), [("#secret", "pw")])
        self.assertEqual(conn.join_line("#SECRET"), "JOIN #SECRET pw")

    def test_a_saved_password_is_not_offered_again(self):
        conn = registered(make_connection(channels="#secret pw"))
        conn.handle_command("join", "#secret pw")
        conn.handle_line(":Apple!u@h JOIN #secret")
        self.assertEqual(getattr(conn.frame, "offered_keys", []), [])

    def test_joining_without_one(self):
        conn = registered(make_connection())
        conn.handle_command("join", "#open")
        conn.handle_line(":Apple!u@h JOIN #open")
        self.assertEqual(getattr(conn.frame, "offered_keys", []), [])


class SavingAPasswordTests(WindowTestCase):
    def test_saying_yes(self):
        conn = self.sign_in()
        self.frame.ask_channel_key(conn, "#secret", "pw")
        settle()
        self.assertEqual(self.saved[-1].servers[0].channels, "#test, #secret pw")
        self.assertEqual(conn.profile.channels, "#test, #secret pw")
        self.assertIn("MessageBox: Remember the channel password", self.shown)
        self.assertIn("Saved #secret with its password", " ".join(self.speaker.spoken))

    def test_a_new_password_replaces_the_old(self):
        conn = self.sign_in()
        self.frame.ask_channel_key(conn, "#test", "pw")
        self.assertEqual(self.saved[-1].servers[0].channels, "#test pw")

    def test_saying_no(self):
        conn = self.sign_in()
        with mock.patch("wx.MessageBox", return_value=wx.NO):
            self.frame.ask_channel_key(conn, "#secret", "pw")
        self.assertEqual(self.saved, [])


if __name__ == "__main__":
    unittest.main()
