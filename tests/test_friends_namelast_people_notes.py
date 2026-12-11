"""Releases 6.4 to 6.6: /speak friends, the last talker's name to the typing box
(/namelast, Control+Shift+4), and your notes in the people list (people_notes,
off at first)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.app_info import VERSION
from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import Settings, settings_from_data
from test_window import WindowTestCase, settle


class FriendsNameLastTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def said(self):
        return self.speaker.spoken[-1]

    def hear(self, who, text):
        self.conn.handle_line(f":{who}!u@h PRIVMSG #test :{text}")
        settle()

    def test_speak_friends(self):
        self.frame.commands.handle("/notify add carol")
        self.frame.commands.handle("/speak friends")
        settle()
        self.assertIn(
            "In #test, only your friends and messages that mention you are spoken.", self.lines()[-1]
        )
        spoken = len(self.speaker.spoken)
        self.hear("dave", "not a friend")
        self.assertEqual(len(self.speaker.spoken), spoken, "not spoken")
        self.assertIn("not a friend", self.lines()[-1], "still shown")
        self.hear("carol", "a friend")
        self.assertIn("carol: a friend", self.said())
        self.hear("dave", "Apple, you there?")
        self.assertIn("Apple, you there?", self.said(), "a mention")
        self.frame.commands.handle("/speak next")
        settle()
        self.assertIn("Everything in #test is spoken.", self.lines()[-1], "friends goes on to all")
        loaded = settings_from_data({"place_speech": [["m1", "#a", "friends"]]}, [])
        self.assertEqual(loaded.place_speech, (("m1", "#a", "friends"),))

    def test_name_last(self):
        box = self.frame.input_box
        self.hear("carol", "hello")
        self.frame.commands.handle("/namelast")
        self.assertEqual(box.GetValue(), "carol: ")
        self.assertEqual(self.said(), "carol put in the typing box.")
        box.SetValue("thanks ")
        box.SetInsertionPointEnd()
        self.hear("dave", "hi")
        self.frame.commands.handle("/namelast")
        self.assertEqual(box.GetValue(), "thanks dave")

    def test_key(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+4"], "/namelast")


class PeopleNotesTests(WindowTestCase):
    settings_changes = {"people_list": True}

    def test_people_list_says_notes(self):
        self.assertFalse(Settings().people_notes)
        conn = self.sign_in()
        conn.handle_line(":srv 353 Apple = #test :Apple helper bob")
        conn.handle_line(":srv 366 Apple #test :End")
        self.frame.commands.handle("/personnote helper fixes bugs")
        self.frame.people.refresh(force=True)
        self.assertNotIn("helper, note: fixes bugs", self.frame.people.shown, "off at first")
        self.frame.settings = replace(self.frame.settings, people_notes=True)
        self.frame.people.refresh(force=True)
        self.assertIn("helper, note: fixes bugs", self.frame.people.shown)
        self.assertIn("bob", self.frame.people.shown)


class ShareClientTests(WindowTestCase):
    """Release 6.7: /shareclient, Control+Shift+5."""

    def test_share_client(self):
        self.sign_in()
        box = self.frame.input_box
        self.frame.commands.handle("/shareclient")
        text = box.GetValue()
        self.assertIn(f"latest version of Simple IRC, version {VERSION} by Apple.", text)
        self.assertIn("https://github.com/liseo21/SympleIrc/releases/latest", text)
        self.assertIn("Enter sends it", self.speaker.spoken[-1])
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+5"], "/shareclient")
