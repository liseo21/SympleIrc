"""Spelling in the typing box (release 1.10): ui/spelling.py, Control+D and /spell,
with a pretend spell checker, and the real Windows one where there is one."""

import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import wx

import support

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.ui import spelling
from simple_irc.ui.spelling import SuggestDialog, describe, load_words, misspelt, put_in, save_word, word_at
from simple_irc.ui.windows_spelling import Misspelt, WindowsSpelling
from test_window import WindowTestCase, check_labels, press

KNOWN = {"i", "the", "message", "from", "hello", "see", "and", "to", "say", "msg", "at", "join", "mail"}
SUGGESTIONS = {"teh": ["the", "ten", "tea"], "mesage": ["message", "menage"]}


class PretendChecker:
    """Every run of letters not in KNOWN is misspelt, the way Windows finds words."""

    problem = ""

    def __init__(self, ready=True, problem=""):
        self._ready = ready
        self.problem = problem

    @property
    def ready(self):
        return self._ready

    def check(self, text):
        return [
            Misspelt(m.start(), len(m.group()))
            for m in re.finditer(r"[A-Za-z']+", text)
            if m.group().lower() not in KNOWN
        ]

    def suggest(self, word):
        return SUGGESTIONS.get(word.lower(), [])


def words(text, found):
    return [m.word(text) for m in found]


class FindingTests(unittest.TestCase):
    def setUp(self):
        self.checker = PretendChecker()

    def test_finding_words(self):
        text = "I see teh mesage"
        self.assertEqual(words(text, misspelt(text, self.checker, [], set())), ["teh", "mesage"])

    def test_nicknames_never_count(self):
        text = "Bob: teh message, CAROL"
        self.assertEqual(words(text, misspelt(text, self.checker, ["bob", "Carol"], set())), ["teh"])

    def test_links_channels_and_addresses_never_count(self):
        text = "see https://exmple.com/pth and www.blorg.net, #pythn &locl and mail fred@exmple.org teh"
        self.assertEqual(words(text, misspelt(text, self.checker, [], set())), ["teh"])

    def test_the_command_never_counts(self):
        text = "/notice bob teh"
        self.assertEqual(words(text, misspelt(text, self.checker, ["bob"], set())), ["teh"])

    def test_your_own_words_never_count(self):
        text = "Teh irc"
        self.assertEqual(words(text, misspelt(text, self.checker, [], {"teh"})), ["irc"])

    def test_the_word_the_cursor_is_on(self):
        text = "teh and mesage"
        found = misspelt(text, self.checker, [], set())
        self.assertEqual(word_at(found, 0), found[0])
        self.assertEqual(word_at(found, 3), found[0], "just after it")
        self.assertIsNone(word_at(found, 5))
        self.assertEqual(word_at(found, 10), found[1])

    def test_putting_a_suggestion_in(self):
        text = "say teh word"
        found = misspelt(text, self.checker, [], set())
        self.assertEqual(put_in(text, found[0], "the"), ("say the word", 7))

    def test_how_it_is_said(self):
        text = "teh mesage"
        found = misspelt(text, self.checker, [], set())
        self.assertEqual(describe(text, []), "No misspelt words.")
        self.assertEqual(describe(text, found[:1]), "Misspelt: teh.")
        self.assertEqual(describe(text, found), "2 misspelt words: teh, mesage.")


class WordsFileTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp(dir=support.TEST_APPDATA)) / "spelling_words.txt"

    def test_adding_and_reading(self):
        self.assertEqual(load_words(self.path), set(), "no file yet")
        self.assertTrue(save_word("Libera", self.path))
        self.assertTrue(save_word("libera", self.path), "already there")
        self.assertTrue(save_word("znc", self.path))
        self.assertEqual(load_words(self.path), {"libera", "znc"})
        self.assertEqual(self.path.read_text(encoding="utf-8"), "libera\nznc\n")

    def test_what_is_not_a_word(self):
        self.assertFalse(save_word("", self.path))
        self.assertFalse(save_word("two words", self.path))
        self.assertFalse(save_word("x" * 101, self.path))
        self.path.write_text("good\n\ntwo words\n" + "y" * 101 + "\n", encoding="utf-8")
        self.assertEqual(load_words(self.path), {"good"})

    def test_too_many(self):
        with mock.patch.object(spelling, "MAX_WORDS", 2):
            self.assertTrue(save_word("one", self.path))
            self.assertTrue(save_word("two", self.path))
            self.assertFalse(save_word("three", self.path))
        self.assertEqual(load_words(self.path), {"one", "two"})


class DialogTests(unittest.TestCase):
    def test_labels(self):
        for suggestions in (["the", "ten"], []):
            dialog = SuggestDialog(None, "teh", suggestions)
            self.addCleanup(dialog.Destroy)
            check_labels(self, dialog)
            self.assertEqual(dialog.use_button.IsEnabled(), bool(suggestions))


@unittest.skipUnless(WindowsSpelling().ready, "Windows has no spell checker here")
class RealWindowsTests(unittest.TestCase):
    def test_the_windows_spell_checker(self):
        checker = WindowsSpelling()
        self.addCleanup(checker.close)
        text = "I read teh message"
        self.assertEqual(words(text, checker.check(text)), ["teh"])
        self.assertIn("the", checker.suggest("teh"))
        self.assertEqual(checker.check(""), [])


class SpellCommandTests(WindowTestCase):
    settings_changes = {"spell_check": True}

    def setUp(self):
        super().setUp()
        self.checker = PretendChecker()
        self.frame.spelling.checker = self.checker
        self.answer = "use"  # what the suggestions window does
        self.pick = 0
        self.offered = []

    def show_modal(self, dialog):
        if isinstance(dialog, SuggestDialog):
            self.offered.append([dialog.choices.GetString(i) for i in range(dialog.choices.GetCount())])
            if self.answer == "use":
                dialog.choices.SetSelection(self.pick)
                press(dialog.use_button)
            elif self.answer == "add":
                press(dialog.add_button)
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def type(self, text, cursor=None):
        box = self.frame.input_box
        box.SetValue(text)
        box.SetInsertionPoint(len(text) if cursor is None else cursor)

    def said(self):
        return self.speaker.spoken[-1]

    def test_saying_the_misspelt_words(self):
        self.type("I see teh mesage")
        self.frame.commands.handle("/spell")
        self.assertIn("2 misspelt words: teh, mesage.", self.said())
        self.assertEqual(self.offered, [], "the first press only says them")

    def test_again_puts_a_suggestion_in(self):
        self.type("I see teh mesage", cursor=8)
        self.frame.commands.handle("/spell")
        self.pick = 0
        self.frame.commands.handle("/spell")
        self.assertEqual(self.offered, [["the", "ten", "tea"]])
        box = self.frame.input_box
        self.assertEqual(box.GetValue(), "I see the mesage")
        self.assertEqual(box.GetInsertionPoint(), 9, "just after the word")
        self.assertIn("the put in. Misspelt: mesage.", self.said())
        self.frame.commands.handle("/spell")  # straight on to the next one
        self.assertEqual(box.GetValue(), "I see the message")
        self.assertIn("No more misspelt words.", self.said())

    def test_the_first_word_when_the_cursor_is_on_none(self):
        self.type("teh and mesage", cursor=5)
        self.frame.commands.handle("/spell")
        self.frame.commands.handle("/spell")
        self.assertEqual(self.frame.input_box.GetValue(), "the and mesage")

    def test_changing_the_text_starts_again(self):
        self.type("teh")
        self.frame.commands.handle("/spell")
        self.type("teh mesage")
        self.frame.commands.handle("/spell")
        self.assertEqual(self.offered, [])
        self.assertIn("2 misspelt words", self.said())

    def test_cancel_leaves_it(self):
        self.answer = "cancel"
        self.type("teh")
        self.frame.commands.handle("/spell")
        self.frame.commands.handle("/spell")
        self.assertEqual(self.frame.input_box.GetValue(), "teh")

    def test_adding_a_word(self):
        self.answer = "add"
        self.type("znc rocks", cursor=0)
        self.frame.commands.handle("/spell")
        self.frame.commands.handle("/spell")
        self.assertIn("znc added to your words. Misspelt: rocks.", self.said())
        self.assertEqual(load_words(), {"znc"}, "kept in the file beside the settings")
        self.frame.spelling.own_words = None  # as if the program started again
        self.type("znc")
        self.frame.commands.handle("/spell")
        self.assertIn("No misspelt words.", self.said())

    def test_nicknames_here_are_spelt_right(self):
        self.sign_in()
        self.type("Bob: hello carol")
        self.frame.commands.handle("/spell")
        self.assertIn("No misspelt words.", self.said())

    def test_spelling_some_text(self):
        self.frame.commands.handle("/spell teh message")
        self.assertIn("Misspelt: teh.", self.said())

    def test_nothing_typed(self):
        self.frame.commands.handle("/spell")
        self.assertIn(spelling.NOTHING_TYPED, self.said())

    def test_no_spell_checker(self):
        self.frame.spelling.checker = PretendChecker(ready=False, problem="Windows has no spell checker")
        self.type("teh")
        self.frame.commands.handle("/spell")
        self.assertIn("Spelling cannot be checked: Windows has no spell checker.", self.said())

    def test_off_says_where_to_switch_it_on(self):
        self.frame.settings = replace(self.frame.settings, spell_check=False)
        self.type("teh")
        self.frame.commands.handle("/spell")
        self.assertIn(spelling.SPELLING_OFF, self.said())

    def test_the_key(self):
        self.assertIn(("Ctrl+D", "/spell", ""), DEFAULT_KEYS)


if __name__ == "__main__":
    unittest.main()
