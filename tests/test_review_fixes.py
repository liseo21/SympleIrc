"""What the fresh review before release 3.0 found, each kept fixed: restoring a
backup, mode letters from the server, the topic in Control+R, lists others can
make grow, sound packs, and file names Windows keeps for itself."""

import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import support
from support import make_connection, registered

from simple_irc.network.channel_members import ChannelMembers, chanmode_groups
from simple_irc.network.channel_settings import ChannelState, mode_lines, read_modes
from simple_irc.network.dcc import safe_name
from simple_irc.network.server_connection import MAX_QUERIES
from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.settings import backup
from simple_irc.ui import sounds
from test_scripts import FakeHost

LIBERA = "CHANMODES=eIbq,k,flj,CFLMPQScgimnprstz"


def server(**changes):
    entry = {"id": "s1", "name": "Libera", "server": "irc.libera.chat", "nick": "Apple", "account": ""}
    entry.update(changes)
    return entry


class RestoringPasswordsTests(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="restore-", dir=support.TEST_APPDATA))
        self.current = folder / "settings.json"
        self.current.write_text(
            json.dumps({"servers": [server(password="secret", password_locked=True)]}), encoding="utf-8"
        )

    def restored(self, *servers, **settings):
        text = json.dumps({"servers": list(servers), **settings})
        return json.loads(backup.merged_settings(text, self.current))

    def test_the_same_server_keeps_its_password(self):
        kept = self.restored(server(server="IRC.Libera.Chat"))["servers"][0]
        self.assertEqual(kept["password"], "secret")

    def test_a_different_address_or_account_does_not(self):
        for changes in ({"server": "evil.example"}, {"account": "someone"}, {"nick": "Pear"}, {"id": ""}):
            with self.subTest(changes):
                entry = self.restored(server(**changes))["servers"][0]
                self.assertNotIn("password", entry)
                self.assertNotIn("password_locked", entry)

    def test_a_password_in_the_backup_is_not_used(self):
        entry = self.restored(server(id="other", password="planted"))["servers"][0]
        self.assertNotIn("password", entry)

    def test_scripts_ask_again_before_raw_lines(self):
        data = self.restored(server(), scripts_raw_allowed=["evil.mrc"], scripts=True)
        self.assertNotIn("scripts_raw_allowed", data)
        self.assertTrue(data["scripts"])

    def test_scripts_are_counted_for_the_question(self):
        infos = [
            zipfile.ZipInfo(name)
            for name in ("settings.json", "scripts/a.mrc", "scripts/B.MRC", "scripts/x.txt")
        ]
        self.assertEqual(backup.script_count(infos), 2)


class ScriptVariablesTests(unittest.TestCase):
    def test_a_waiting_save_does_not_write_after_closing(self):
        folder = tempfile.mkdtemp(prefix="scripts-", dir=support.TEST_APPDATA)
        path = os.path.join(folder, "vars.json")
        host = FakeHost()
        engine = ScriptEngine(host, folder, path)
        engine.globals["%x"] = "old"
        engine.mark_dirty()
        engine.close()  # saves now
        with open(path, "w", encoding="utf-8") as handle:
            handle.write('{"%x": "restored"}')  # a backup put back
        for timer in host.timers:
            timer.function()  # the save that was waiting
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"%x": "restored"})


class ModeLetterTests(unittest.TestCase):
    def test_groups(self):
        self.assertEqual(chanmode_groups(LIBERA), ("eIbqk", "flj"))
        self.assertIsNone(chanmode_groups("CHANMODES=b"))

    def test_an_operator_after_a_quiet(self):
        members = ChannelMembers()
        members.set_chanmodes(LIBERA)
        members.add_names("#c", "alice bob")
        members.mode("#c", "+qo", ["*!*@spam", "alice"])
        self.assertTrue(members.is_operator("#c", "alice"))
        members.mode("#c", "+fo", ["#overflow", "bob"])
        self.assertTrue(members.is_operator("#c", "bob"))

    def test_without_the_servers_list_it_is_as_before(self):
        members = ChannelMembers()
        members.add_names("#c", "alice")
        members.mode("#c", "+bo", ["*!*@spam", "alice"])
        self.assertTrue(members.is_operator("#c", "alice"))

    def test_the_limit_after_a_forward(self):
        state = ChannelState("#c")
        read_modes(state, "+Cflnt", ["#overflow", "50"], "eIbqkflj")
        self.assertEqual(state.limit, 50)
        self.assertEqual(state.flags, {"n", "t"})
        state = ChannelState("#c")
        read_modes(state, "+fk", ["#overflow", "secret"], "eIbqkflj")
        self.assertEqual(state.key, "secret")

    def test_the_server_line_reaches_both(self):
        conn = registered(make_connection())
        conn.handle_line(f":srv 005 Apple {LIBERA} :are supported by this server")
        self.assertEqual(conn.members.always, "eIbqk")
        self.assertEqual(conn.channel_settings.takes_value, "eIbqkflj")


class TopicTests(unittest.TestCase):
    def test_spaces_alone_send_nothing(self):
        before = ChannelState("#c", topic="Welcome ", can_change=True)
        after = before.copy()
        after.topic = "Welcome"
        self.assertEqual(mode_lines(before, after), [])

    def test_a_topic_you_cannot_change_is_never_sent(self):
        before = ChannelState("#c", topic="Welcome", flags={"t"})
        after = before.copy()
        after.topic = "Changed"
        self.assertEqual(mode_lines(before, after), [])
        before.can_change = after.can_change = True
        self.assertEqual(mode_lines(before, after), ["TOPIC #c :Changed"])


class GrowingListsTests(unittest.TestCase):
    def test_private_conversations_have_a_limit(self):
        conn = registered(make_connection())
        conn.handle_command("query", "keep")
        for number in range(MAX_QUERIES + 50):
            conn.handle_line(f":bot{number}!u@h PRIVMSG Apple :spam")
        self.assertEqual(len(conn.queries), MAX_QUERIES)
        self.assertIn("keep", conn.queries, "the one you talk in stays")
        self.assertIn(f"bot{MAX_QUERIES + 49}", conn.queries)

    def test_whois_replies_have_a_limit(self):
        conn = registered(make_connection())
        for number in range(500):
            conn.handle_line(f":srv 312 Apple nick{number} irc.example :A server")
        self.assertLessEqual(len(conn.events.whois), 50)
        self.assertLessEqual(len(conn.events.whois_info), 50)


class SoundPackTests(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp(prefix="sounds-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": base}))
        self.enterContext(mock.patch.object(sounds, "FAILED_ZIPS", set()))
        sounds.sounds_folder().mkdir(parents=True, exist_ok=True)

    def test_playing_does_not_list_the_folder(self):
        folder = sounds.sounds_folder() / "Birds"
        folder.mkdir()
        (folder / "join.wav").write_bytes(b"RIFF")
        with mock.patch.object(sounds, "pack_names", side_effect=AssertionError("listed")):
            self.assertEqual(sounds.pack_file("Birds", "join"), folder / "join.wav")
            self.assertIsNone(sounds.pack_file("Birds", "leave"))
            self.assertIsNone(sounds.pack_file("..\\Birds", "join"))
            self.assertIsNone(sounds.pack_file("off", "join"))

    def test_a_zip_that_fails_is_not_tried_again(self):
        (sounds.sounds_folder() / "Broken.zip").write_bytes(b"not a zip")
        with mock.patch.object(sounds, "unpack_zip", wraps=sounds.unpack_zip) as unpack:
            self.assertEqual(sounds.unpack_zips(), [])
            self.assertEqual(sounds.unpack_zips(), [])
        self.assertEqual(unpack.call_count, 1)


class ReservedNameTests(unittest.TestCase):
    def test_more_names_windows_keeps(self):
        for name in ("CONIN$", "conout$.txt", "COM¹.txt", "lpt³"):
            with self.subTest(name):
                self.assertTrue(safe_name(name).startswith("_"))
        self.assertEqual(safe_name("COMMA.txt"), "COMMA.txt")


if __name__ == "__main__":
    unittest.main()
