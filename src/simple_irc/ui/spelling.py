"""Spelling in the typing box (release 1.10): Control+D, or /spell.

With "Check spelling of what I type" on (Speech tab, off at first), Control+D
says the misspelt words in the typing box. Nothing is underlined, as that helps
nobody using a screen reader. Control+D again, with nothing changed, opens a
small list of suggestions for the word the cursor is on (or the first misspelt
one); Enter puts the chosen one in, and Alt+A adds the word to your own words,
kept in spelling_words.txt beside your settings, so it never counts again.
/spell some text says the misspelt words in that text instead.

Nicknames here, channel names, web addresses and email addresses never count as
misspelt, nor does the command at the start of a line such as /msg. The spell
checker is the one built into Windows (windows_spelling.py), in your Windows
language; if there is none, Control+D says so."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.paths import data_folder, write_safely
from simple_irc.ui.mac_spelling import MacSpelling
from simple_irc.ui.windows_spelling import Misspelt, WindowsSpelling

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

WORDS_FILE = "spelling_words.txt"
MAX_WORDS = 5000  # your own words kept
MAX_WORD = 100  # characters in one of them
SKIPPED = re.compile(r"(?:[a-z][a-z0-9+.-]*://|www\.)\S+|[#&][^\s,]+|\S+@\S+\.\S+", re.IGNORECASE)
SPELLING_OFF = "Spell checking is off. Check spelling of what I type is in settings, on the Speech tab."
NOTHING_TYPED = "Nothing is typed to check."


class Checker(Protocol):
    """What a spell checker does: the Windows one, or a pretend one in the tests."""

    problem: str

    @property
    def ready(self) -> bool: ...

    def check(self, text: str) -> list[Misspelt]: ...

    def suggest(self, word: str) -> list[str]: ...


def words_file() -> Path:
    return data_folder() / WORDS_FILE


def load_words(path: Path | None = None) -> set[str]:
    """Your own words, in lower case. A missing or unreadable file is no words."""
    try:
        text = (path or words_file()).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return set()
    words = (line.strip().lower() for line in text.splitlines())
    return {word for word in words if word and len(word) <= MAX_WORD and " " not in word}


def save_word(word: str, path: Path | None = None) -> bool:
    """Add word to your own words. False if it could not be saved or there are too many."""
    path = path or words_file()
    word = word.strip()
    if not word or len(word) > MAX_WORD or " " in word:
        return False
    words = load_words(path)
    if word.lower() in words:
        return True
    if len(words) >= MAX_WORDS:
        return False
    try:
        write_safely(path, "".join(f"{w}\n" for w in sorted(words | {word.lower()})))
    except OSError:
        return False
    return True


def misspelt(text: str, checker: Checker, nicks: list[str], own_words: set[str]) -> list[Misspelt]:
    """The misspelt words in text, leaving out nicknames, channels, links and your own words."""
    skipped = [match.span() for match in SKIPPED.finditer(text)]
    if text.startswith("/"):
        skipped.append((0, len(text.split(" ", 1)[0])))
    names = {irc_lower(nick) for nick in nicks}
    found: list[Misspelt] = []
    for mistake in checker.check(text):
        end = mistake.start + mistake.length
        word = mistake.word(text)
        if not word or any(start < end and mistake.start < stop for start, stop in skipped):
            continue
        if irc_lower(word) in names or word.lower() in own_words:
            continue
        found.append(mistake)
    return found


def word_at(found: list[Misspelt], cursor: int) -> Misspelt | None:
    """The misspelt word the cursor is in, or just after."""
    return next((m for m in found if m.start <= cursor <= m.start + m.length), None)


def put_in(text: str, mistake: Misspelt, replacement: str) -> tuple[str, int]:
    """text with the word replaced, and where the cursor goes: just after it."""
    end = mistake.start + mistake.length
    return text[: mistake.start] + replacement + text[end:], mistake.start + len(replacement)


def describe(text: str, found: list[Misspelt]) -> str:
    if not found:
        return "No misspelt words."
    words = ", ".join(m.word(text) for m in found)
    return f"Misspelt: {words}." if len(found) == 1 else f"{len(found)} misspelt words: {words}."


class SuggestDialog(wx.Dialog):
    """Suggestions for one word. Enter puts the chosen one in; Alt+A adds the word."""

    def __init__(self, parent: wx.Window | None, word: str, suggestions: list[str]) -> None:
        super().__init__(parent, title=f"Spelling of {word}")
        self.chosen: str | None = None  # once ShowModal returns OK
        self.add_word = False
        label = "&Suggestions" if suggestions else "&Suggestions: Windows has none for this word"
        list_label = wx.StaticText(self, label=label)
        self.choices = wx.ListBox(self, choices=suggestions, name="Suggestions", size=(320, 200))
        if suggestions:
            self.choices.SetSelection(0)
        self.use_button = wx.Button(self, label="&Use this one")
        self.use_button.SetDefault()
        self.use_button.Enable(bool(suggestions))
        self.add_button = wx.Button(self, label=f"&Add {word} to my words")
        self.cancel_button = wx.Button(self, wx.ID_CANCEL, "&Cancel")
        self.choices.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.use())
        self.use_button.Bind(wx.EVT_BUTTON, lambda event: self.use())
        self.add_button.Bind(wx.EVT_BUTTON, lambda event: self.add())
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.use_button, 0, wx.RIGHT, 8)
        buttons.Add(self.add_button, 0, wx.RIGHT, 8)
        buttons.Add(self.cancel_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(list_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.choices, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        (self.choices if suggestions else self.add_button).SetFocus()

    def use(self) -> None:
        index = self.choices.GetSelection()
        if index != wx.NOT_FOUND:
            self.chosen = self.choices.GetString(index)
            self.EndModal(wx.ID_OK)

    def add(self) -> None:
        self.add_word = True
        self.EndModal(wx.ID_OK)


class Spelling:
    """Control+D, or /spell [text]."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.checker: Checker | None = None  # made the first time it is needed
        self.own_words: set[str] | None = None
        self.checked: str | None = None  # the typing box as it was when its words were last said

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    def get_checker(self) -> Checker:
        if self.checker is None:
            self.checker = MacSpelling() if sys.platform == "darwin" else WindowsSpelling()
        return self.checker

    def get_own_words(self) -> set[str]:
        if self.own_words is None:
            self.own_words = load_words()
        return self.own_words

    def nicks(self) -> list[str]:
        """Names that are never misspelt: everyone in this channel, your conversations, and you."""
        conn = self.frame.active
        if conn is None:
            return []
        names = [conn.nick, *conn.queries]
        if conn.channel and conn.channel[:1] in ("#", "&"):
            names += conn.members.nicks(conn.channel)
        return names

    def find(self, text: str, checker: Checker) -> list[Misspelt]:
        return misspelt(text, checker, self.nicks(), self.get_own_words())

    def command(self, argument: str = "") -> None:
        if not self.frame.settings.spell_check:
            self.say(SPELLING_OFF)
            return
        checker = self.get_checker()
        if not checker.ready:
            self.say(f"Spelling cannot be checked: {checker.problem or 'the system has no spell checker'}.")
            return
        if argument.strip():
            self.say(describe(argument, self.find(argument, checker)))
            return
        box = self.frame.input_box
        text = box.GetValue()
        if not text.strip():
            self.checked = None
            self.say(NOTHING_TYPED)
            return
        found = self.find(text, checker)
        if not found:
            self.checked = None
            self.say(describe(text, found))
        elif self.checked == text:
            self.suggest(text, word_at(found, box.GetInsertionPoint()) or found[0], checker)
        else:
            self.checked = text
            self.say(describe(text, found) + " Control D again for suggestions.")

    def suggest(self, text: str, mistake: Misspelt, checker: Checker) -> None:
        word = mistake.word(text)
        box = self.frame.input_box
        dialog = SuggestDialog(self.frame, word, checker.suggest(word))
        try:
            answer = dialog.ShowModal()
            chosen, add_word = dialog.chosen, dialog.add_word
        finally:
            dialog.Destroy()
            box.SetFocus()
        if answer != wx.ID_OK:
            return
        if add_word:
            if not save_word(word):
                self.say(f"{word} could not be added to your words.")
                return
            self.get_own_words().add(word.lower())
            done = f"{word} added to your words."
        elif chosen:
            new_text, cursor = put_in(text, mistake, chosen)
            box.SetValue(new_text)
            box.SetInsertionPoint(cursor)
            done = f"{chosen} put in."
        else:
            return
        text = box.GetValue()
        left = self.find(text, checker)
        self.checked = text if left else None
        self.say(f"{done} {describe(text, left) if left else 'No more misspelt words.'}")
