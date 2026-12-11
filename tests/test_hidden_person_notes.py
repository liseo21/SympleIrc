"""Releases 4.92 and 4.93: the reading keys can skip messages /hidewords hides
(skip_hidden, off at first), and notes about people (/personnote, Shift+F12)."""

from dataclasses import replace

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import settings_from_data
from test_window import WindowTestCase, settle


class HiddenPersonNoteTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()

    def hear(self, who, text, where="#test"):
        self.conn.handle_line(f":{who}!u@h PRIVMSG {where} :{text}")
        settle()

    def said(self):
        return self.speaker.spoken[-1]

    def read_back(self, times):
        review = self.frame.review
        review.chat_pos = None
        for _ in range(times):
            review.step("chat", -1)
        return self.speaker.spoken[-times:]

    def test_skip_hidden(self):
        self.frame.commands.handle("/hidewords spoiler")
        self.hear("carol", "big spoiler here")
        self.hear("dave", "Apple, no spoiler for you")  # names you: never hidden
        self.hear("erin", "normal words")
        self.assertIn("carol: big spoiler here", " ".join(self.read_back(3)), "off at first")
        self.frame.settings = replace(self.frame.settings, skip_hidden=True)
        said = " ".join(self.read_back(3))
        self.assertNotIn("big spoiler", said)
        self.assertIn("Apple, no spoiler for you", said)
        self.assertIn("normal words", said)

    def test_person_note(self):
        self.frame.commands.handle("/personnote carol")
        self.assertEqual(self.said(), "No note for carol. /personnote carol and words saves one.")
        self.frame.commands.handle("/personnote carol met at the meetup")
        self.assertEqual(self.said(), "Saved. You will hear it the first time carol talks.")
        self.hear("Carol", "hello")
        self.assertIn("Your note for Carol: met at the meetup", self.lines()[-1])
        self.hear("Carol", "again")
        self.assertNotIn("Your note", self.lines()[-1], "said only the first time")
        self.frame.commands.handle("/notethis")
        self.assertEqual(self.said(), "Your note for Carol: met at the meetup")
        self.frame.commands.handle("/personnote")
        self.assertEqual(self.said(), "1 note. carol: met at the meetup.")
        self.frame.commands.handle("/personnote carol off")
        self.assertEqual(self.said(), "Took away the note for carol.")
        self.frame.commands.handle("/notethis")
        self.assertEqual(self.said(), "No note for Carol. /personnote Carol and words saves one.")

    def test_notes_kept(self):
        self.frame.commands.handle("/personnote dave owes me a book")
        self.assertIn("owes me a book", [note for _, _, note in self.frame.settings.person_notes])
        loaded = settings_from_data({"person_notes": [["m1", "Dave", "a  note"], ["m1", "", "x"], 5]}, [])
        self.assertEqual(loaded.person_notes, (("m1", "dave", "a note"),))

    def test_keys(self):
        keys = {key: command for key, command, _ in DEFAULT_KEYS}
        self.assertEqual(keys["Shift+F12"], "/notethis")
