"""Releases 4.94 to 4.96: a Windows voice for one person (/personvoice), going
forward to the answer to a message (/answeredby, Control+Shift+F11), and saving
a note about whoever sent the message you are on (/notethis and words)."""

from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import settings_from_data
from test_window import WindowTestCase, settle


class VoiceAnswerNoteTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch(
            "simple_irc.ui.speech.all_voices", return_value=["Microsoft David", "Microsoft Zira"]
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.conn = self.sign_in()

    def hear(self, who, text):
        self.conn.handle_line(f":{who}!u@h PRIVMSG #test :{text}")
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def test_person_voice(self):
        self.frame.commands.handle("/personvoice carol")
        self.assertIn("carol is spoken as everything else is", self.said())
        self.frame.commands.handle("/personvoice carol 2 70")
        self.assertEqual(self.said(), "carol's new messages are now spoken by Microsoft Zira, at speed 70.")
        self.frame.commands.handle("/personvoice carol speed 30")
        self.assertIn("at speed 30", self.said())
        self.frame.commands.handle("/personvoice")
        self.assertEqual(self.said(), "1 with a voice of their own. carol: Microsoft Zira, speed 30.")
        spoken = len(self.speaker.spoken)
        with mock.patch("simple_irc.ui.speech.say_with") as say_with:
            self.hear("Carol", "in my own voice")
            self.hear("dave", "in the usual voice")
        say_with.assert_called_once()
        self.assertEqual(say_with.call_args.args[:2], ("Microsoft Zira", 30))
        self.assertEqual(len(self.speaker.spoken), spoken + 1, "only dave is spoken the usual way")
        self.frame.commands.handle("/personvoice carol off")
        self.assertEqual(self.frame.settings.person_voices, ())
        self.frame.commands.handle("/personvoice carol 9")
        self.assertIn("no voice number 9", self.said())

    def test_person_voice_comes_before_channel_voice(self):
        self.frame.commands.handle("/channelvoice 1")
        self.frame.commands.handle("/personvoice carol 2")
        with mock.patch("simple_irc.ui.speech.say_with") as say_with:
            self.hear("carol", "hello")
        self.assertEqual(say_with.call_args.args[0], "Microsoft Zira")

    def test_answered_by(self):
        self.hear("carol", "anyone know python?")
        self.hear("dave", "lunch time")
        self.hear("erin", "carol: yes, I do")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        review.step("chat", -1)
        review.step("chat", -1)
        self.assertIn("anyone know python?", self.said())
        self.frame.commands.handle("/answeredby")
        self.assertIn("erin: carol: yes, I do", self.said())
        self.frame.commands.handle("/answeredby")
        self.assertEqual(self.said(), "Nobody has answered erin after this.")

    def test_note_this_saves(self):
        self.hear("carol", "hi all")
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/notethis   met at  the meetup")
        self.assertEqual(self.said(), "Saved a note about carol.")
        self.frame.commands.handle("/notethis")
        self.assertEqual(self.said(), "Your note for carol: met at the meetup")
        self.hear("carol", "back again")
        self.assertIn("Your note for carol", self.lines()[-1], "said the next time they talk")

    def test_kept_and_keys(self):
        loaded = settings_from_data({"person_voices": [["m1", "Bob", "70|Zira"], ["m1", "x", ""]]}, [])
        self.assertEqual(loaded.person_voices, (("m1", "bob", "70|Zira"),))
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Ctrl+Shift+F11"], "/answeredby")
