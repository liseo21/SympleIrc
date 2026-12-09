"""Releases 3.28 to 3.30: a message for someone when they are next seen (tells.py),
a Windows voice for one channel (channel_voice.py), and exporting saved messages
(saved_messages.py, saved_window.py)."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import support
from support import FakeFrame, make_connection, registered

from simple_irc.settings import saved_messages
from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.saved_messages import SavedMessage
from simple_irc.settings.settings_store import (
    DEFAULT_SETTINGS,
    clean_place_voices,
    place_voice,
    settings_from_data,
    with_channel_renamed,
    with_place_voice,
)
from test_window import WindowTestCase, settle

# ---- 3.28: /tell -----------------------------------------------------------------------------


class TellTests(unittest.TestCase):
    def setUp(self):
        self.conn = make_connection(FakeFrame())
        registered(self.conn, ("#test",))
        self.conn.tells.add("Bob", "see you at 8")

    def test_sent_when_they_join(self):
        self.conn.handle_line(":bob!u@h JOIN #test")
        self.assertIn("PRIVMSG bob :see you at 8", self.conn.sent)
        self.assertEqual(self.conn.tells.waiting, [])
        self.assertTrue(any("bob was just seen" in m.text for m in self.conn.frame.messages))
        self.conn.sent.clear()
        self.conn.handle_line(":bob!u@h JOIN #test")
        self.assertEqual(self.conn.sent, [], "only once")

    def test_sent_when_they_speak_or_change_nickname(self):
        self.conn.handle_line(":carol!u@h PRIVMSG #test :hi")
        self.assertEqual(self.conn.sent, [])
        self.conn.handle_line(":bobby!u@h NICK :bob")
        self.assertIn("PRIVMSG bob :see you at 8", self.conn.sent)
        self.conn.tells.add("carol", "hello")
        self.conn.handle_line(":carol!u@h PRIVMSG #test :hi again")
        self.assertIn("PRIVMSG carol :hello", self.conn.sent)

    def test_listing_and_cancelling(self):
        self.assertIn("1, for Bob: see you at 8", self.conn.tells.listed())
        self.assertIn("There is no number 3", self.conn.tells.cancel("3"))
        self.assertEqual(self.conn.tells.cancel("1"), "Cancelled the message for Bob: see you at 8")
        self.assertIn("No messages are waiting", self.conn.tells.listed())

    def test_key(self):
        self.assertIn(("Ctrl+Shift+F8", "/tell ...", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Ctrl+Shift+F8"))


class TellWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/tell bob hi")
        self.assertIn("Connect to a server first", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/tell bob see you at 8")
        self.assertIn("When bob is next seen", self.speaker.spoken[-1])
        self.frame.commands.handle("/tell")
        self.assertIn("1, for bob: see you at 8", self.speaker.spoken[-1])
        self.frame.commands.handle("/tell Apple hi")
        self.assertIn("That is you", self.speaker.spoken[-1])
        self.frame.commands.handle("/tell #test hi")
        self.assertIn("Usage: /tell", self.speaker.spoken[-1])
        conn.sent.clear()
        conn.handle_line(":bob!u@h PRIVMSG #test :back")
        settle()
        self.assertIn("PRIVMSG bob :see you at 8", conn.sent)
        self.frame.commands.handle("/tell cancel all")
        self.assertEqual(self.speaker.spoken[-1], "Cancelled them all.")


# ---- 3.29: a voice for one channel ---------------------------------------------------------------


class VoiceTableTests(unittest.TestCase):
    def test_table(self):
        table = with_place_voice((), "s1", "#Work", "Microsoft Zira", 70)
        self.assertEqual(table, (("s1", "#work", "70|Microsoft Zira"),))
        self.assertEqual(place_voice(table, "s1", "#WORK"), ("Microsoft Zira", 70))
        self.assertIsNone(place_voice(table, "s2", "#work"))
        self.assertEqual(with_place_voice(table, "s1", "#work", "", 0), ())

    def test_cleaned_from_the_file(self):
        raw = [
            ["s1", "#a", "70|Zira"],
            ["s1", "#b", "170|Zira"],
            ["s1", "#c", "x|Zira"],
            ["s1", "#d", "50|"],
            5,
        ]
        self.assertEqual(clean_place_voices(raw), (("s1", "#a", "70|Zira"),))
        loaded = settings_from_data({"place_voices": [["s1", "#a", "70|Zira"]]})
        self.assertEqual(loaded.place_voices, (("s1", "#a", "70|Zira"),))
        self.assertEqual(DEFAULT_SETTINGS.place_voices, ())

    def test_follows_a_renamed_channel(self):
        settings = replace(DEFAULT_SETTINGS, place_voices=(("s1", "#work", "70|Zira"),))
        self.assertEqual(
            with_channel_renamed(settings, "s1", "#work", "#jobs").place_voices, (("s1", "#jobs", "70|Zira"),)
        )

    def test_key(self):
        self.assertIn(("Ctrl+Shift+F7", "/channelvoice ...", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Ctrl+Shift+F7"))


class VoiceWindowTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch(
            "simple_irc.ui.speech.all_voices", return_value=["Microsoft David", "Microsoft Zira"]
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_choosing_and_hearing(self):
        conn = self.sign_in()
        self.frame.commands.handle("/channelvoice")
        self.assertIn("#test is spoken as everything else is", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelvoice list")
        self.assertIn("2 Windows voices: 1, Microsoft David. 2, Microsoft Zira.", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelvoice 2 70")
        self.assertEqual(
            self.speaker.spoken[-1], "New messages in #test are now spoken by Microsoft Zira, at speed 70."
        )
        self.assertEqual(self.saved[-1].place_voices, (("loc1", "#test", "70|Microsoft Zira"),))
        self.frame.commands.handle("/channelvoice speed 30")
        self.assertIn("at speed 30", self.speaker.spoken[-1])
        spoken = len(self.speaker.spoken)
        with mock.patch("simple_irc.ui.speech.say_with") as say_with:
            conn.handle_line(":bob!u@h PRIVMSG #test :in its own voice")
            settle()
        say_with.assert_called_once()
        self.assertEqual(say_with.call_args.args[:2], ("Microsoft Zira", 30))
        self.assertEqual(len(self.speaker.spoken), spoken, "not also spoken the usual way")
        self.frame.commands.handle("/channelvoice off")
        self.assertEqual(self.frame.settings.place_voices, ())

    def test_mistakes(self):
        self.frame.commands.handle("/channelvoice list")
        self.assertIn("Go to a channel", self.speaker.spoken[-1])
        self.sign_in()
        self.frame.commands.handle("/channelvoice 5")
        self.assertIn("There is no voice number 5", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelvoice speed 70")
        self.assertIn("has no voice of its own yet", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelvoice 1 300")
        self.assertIn("from 0 to 100", self.speaker.spoken[-1])
        self.frame.commands.handle("/channelvoice loud")
        self.assertIn("Usage: /channelvoice", self.speaker.spoken[-1])


# ---- 3.30: exporting saved messages ---------------------------------------------------------------


class ExportTests(unittest.TestCase):
    ITEMS = [
        SavedMessage("bob: the answer", "Libera, #python", "2026-12-09 14:05", "check this"),
        SavedMessage("carol: hi"),
    ]

    def test_as_text(self):
        self.assertEqual(
            saved_messages.as_text(self.ITEMS),
            "bob: the answer\nNote: check this\nLibera, #python, saved 2026-12-09 14:05\n\ncarol: hi\n",
        )

    def test_written(self):
        from simple_irc.ui.saved_window import write_export

        folder = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA))
        told = write_export(self.ITEMS, str(folder / "mine"))
        self.assertEqual(told, f"Exported 2 messages to {folder / 'mine.txt'}.")
        self.assertTrue((folder / "mine.txt").read_text(encoding="utf-8-sig").startswith("bob: the answer"))
        self.assertIn("could not be written", write_export(self.ITEMS, str(folder / "no" / "such" / "x.txt")))


class ExportWindowTests(WindowTestCase):
    def test_typed(self):
        with mock.patch.object(saved_messages, "load", return_value=[]):
            self.frame.commands.handle("/exportsaved")
        self.assertIn("You have no saved messages", self.speaker.spoken[-1])
        folder = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA))
        items = [SavedMessage("older"), SavedMessage("newer")]
        with mock.patch.object(saved_messages, "load", return_value=items):
            self.frame.commands.handle(f'/exportsaved "{folder / "out.txt"}"')
        self.assertIn("Exported 2 messages", self.speaker.spoken[-1])
        self.assertEqual((folder / "out.txt").read_text(encoding="utf-8-sig"), "newer\n\nolder\n")


if __name__ == "__main__":
    unittest.main()
