"""Releases 4.97 to 5.0: /aboutthis says your note and their voice, your note
when someone joins (note_on_join), /personnote here, and a click and the name
when someone starts typing (typing_click). The choices are off at first."""

from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.settings_store import Settings
from simple_irc.settings.sound_choices import EVENTS
from simple_irc.ui.sounds import SOUND_NOTES
from test_window import WindowTestCase, settle


class AboutJoinTypingTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def said(self):
        return self.speaker.spoken[-1]

    def choose(self, **changes):
        self.frame.settings = replace(self.frame.settings, **changes)

    def test_off_at_first(self):
        self.assertFalse(Settings().note_on_join)
        self.assertFalse(Settings().typing_click)
        self.assertIn("typing", EVENTS)
        self.assertIn("typing", SOUND_NOTES)

    def test_about_this_says_note_and_voice(self):
        self.frame.commands.handle("/personnote carol met at the meetup")
        self.choose(person_voices=(("loc1", "carol", "70|Microsoft Zira"),))
        self.conn.handle_line(":carol!u@h PRIVMSG #test :hi")
        settle()
        review = self.frame.review
        review.chat_pos = None
        review.step("chat", -1)
        self.frame.commands.handle("/aboutthis")
        self.assertIn("Your note: met at the meetup. Spoken by Microsoft Zira.", self.said())

    def test_note_on_join(self):
        self.frame.commands.handle("/personnote dave owes me a book")
        self.conn.handle_line(":dave!u@h JOIN #test")
        settle()
        self.assertNotIn("Your note for dave", " ".join(self.lines()[-2:]), "off at first")
        self.choose(note_on_join=True)
        self.conn.handle_line(":dave!u@h JOIN #other")
        settle()
        self.assertIn("Your note for dave: owes me a book", self.lines()[-1])
        self.conn.handle_line(":dave!u@h PRIVMSG #test :hello")
        settle()
        self.assertNotIn("Your note", self.lines()[-1], "only once")

    def test_person_note_here(self):
        self.frame.commands.handle("/personnote bob a friend")
        self.frame.commands.handle("/personnote zed not here")
        self.frame.commands.handle("/personnote here")
        self.assertEqual(self.said(), "1 in #test with a note. bob: a friend.")

    def test_typing_click(self):
        self.choose(typing_click=True)
        spoken = len(self.speaker.spoken)
        with mock.patch.object(self.frame, "play_sound") as play:
            self.conn.handle_line("@+typing=active :bob!u@h TAGMSG #test")
            self.conn.handle_line("@+typing=active :bob!u@h TAGMSG #test")  # still typing: once
            self.conn.handle_line("@+typing=active :carol!u@h TAGMSG #elsewhere")  # not where you are
            self.conn.handle_line("@+typing=active :carol!u@h TAGMSG Apple")  # to you privately
            settle()
        self.assertEqual([call.args[0] for call in play.call_args_list], ["typing", "typing"])
        self.assertEqual(self.speaker.spoken[spoken:], ["bob", "carol"])
        self.assertFalse(any("is typing" in line for line in self.lines()))

    def test_typing_off_keeps_old_way(self):
        self.choose(hear_typing=True)
        with mock.patch.object(self.frame, "play_sound") as play:
            self.conn.handle_line("@+typing=active :bob!u@h TAGMSG #test")
            self.conn.handle_line("@+typing=active :carol!u@h TAGMSG Apple")
            settle()
        play.assert_not_called()
        self.assertIn("carol is typing to you.", self.lines()[-1])
