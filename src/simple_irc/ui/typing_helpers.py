"""Help with typing in the typing box: Up and Down bring back what you typed
before, and Tab finishes a name of someone in the channel.

Tab still moves to the next control as usual when there is nothing to finish
(the box is empty, or you have just typed a space), so you can always Tab
out of the box. Shift+Tab always moves back."""

from __future__ import annotations

import difflib
import re
from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui import emoji_support, typed_kept

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

MAX_TYPED = 100  # lines remembered for Up and Down (kept after closing only if you chose that, 8.7)


def command_names() -> list[str]:
    """Every typed command, in alphabetical order, for Tab (release 3.77)."""
    from simple_irc.network.connection_commands import CONNECTION_COMMANDS
    from simple_irc.ui.typed_commands import COMMANDS

    return sorted({*COMMANDS, *CONNECTION_COMMANDS} - {""})


def closest_commands(word: str) -> list[str]:
    """The one or two commands nearest a mistyped one, such as join for jion (release 4.48)."""
    return difflib.get_close_matches(word.lower(), command_names(), n=2, cutoff=0.7)


def word_before(text: str, cursor: int) -> int:
    """Where the word before cursor starts, with any spaces after it: what
    Control+Backspace deletes (release 4.81)."""
    start = cursor
    while start > 0 and text[start - 1].isspace():
        start -= 1
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    return start


class TypedHistory:
    """The lines you typed, newest last, and where Up and Down have got to."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.position: int | None = None  # None: not stepping, at the box's own text
        self.draft = ""  # what was in the box before you pressed Up

    def add(self, line: str) -> None:
        if line and (not self.lines or self.lines[-1] != line):
            self.lines.append(line)
            del self.lines[:-MAX_TYPED]
        self.position = None

    def older(self, current: str) -> str | None:
        """Up: the line before. None if there is nothing older."""
        if not self.lines:
            return None
        if self.position is None:
            self.draft = current
            self.position = len(self.lines)
        if self.position == 0:
            return None
        self.position -= 1
        return self.lines[self.position]

    def newer(self) -> str | None:
        """Down: the line after, or what you had typed before pressing Up. None if
        you were not stepping through."""
        if self.position is None:
            return None
        self.position += 1
        if self.position >= len(self.lines):
            self.position = None
            return self.draft
        return self.lines[self.position]


WORD = re.compile(r"[^\W_][\w'-]*[^\W_]")  # a word in a message, for Tab (release 6.0)
WORD_LONGEST = 5  # Tab finishes only words this long or longer
MIN_TYPED = 3  # once this many letters are typed
MAX_WORDS = 20  # most words offered


def complete(text: str, cursor: int, names: list[str]) -> list[str]:
    """Every way to finish the word before cursor with one of names, as the whole
    new text up to the cursor. A name at the start of the line gets ": " after it,
    elsewhere a space. Matching ignores capitals, the IRC way."""
    before = text[:cursor]
    start = before.rfind(" ") + 1
    word = before[start:]
    if not word:
        return []
    key = irc_lower(word.lstrip("@"))
    ending = ": " if start == 0 else " "
    return [before[:start] + name + ending for name in names if irc_lower(name).startswith(key)]


class TypingHelpers:
    """Up, Down and Tab in the typing box."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.shared = TypedHistory()
        self.per_place: dict[tuple[str, str], TypedHistory] = {}  # release 3.49
        self.never_kept: set[str] = set()  # lines typed to NickServ and the like (release 9.1)
        # Pressing Tab again goes on to the next name: (the choices, which one, the text after).
        self.choices: list[str] = []
        self.choice = 0
        self.after = ""
        self.filled = ""  # what Tab last put in the box

    @property
    def history(self) -> TypedHistory:
        """What Up and Down step through: everything you typed, or, if you chose it
        on the Keys tab (release 3.49), only what you typed where you are now."""
        if not self.frame.settings.history_per_place:
            return self.shared
        key = self.frame.buffers.typing_key() or ("", "")
        found = self.per_place.get(key)
        if found is None:
            found = self.per_place[key] = TypedHistory()
        return found

    def on_text(self, event: wx.CommandEvent) -> None:
        """What is in the typing box changed: tell whoever you are typing to, if you
        switched that on in settings and the server allows it (IRCv3 typing)."""
        event.Skip()
        frame = self.frame
        conn = frame.servers.active
        if conn is None or not conn.channel or not frame.settings.share_typing:
            return
        text = frame.input_box.GetValue()
        conn.send_typing(conn.channel, "active" if text.strip() and not text.startswith("/") else "done")

    def on_key(self, event: wx.KeyEvent) -> None:
        code = event.GetKeyCode()
        plain = not (event.ControlDown() or event.AltDown())
        if code == wx.WXK_TAB and plain and not event.ShiftDown():
            if self.tab():
                return
            self.choices = []
            self.frame.input_box.Navigate(wx.NavigationKeyEvent.IsForward)
            return
        if code == wx.WXK_TAB and plain:  # Shift+Tab
            self.choices = []
            self.frame.input_box.Navigate(wx.NavigationKeyEvent.IsBackward)
            return
        self.choices = []
        if code == wx.WXK_ESCAPE and plain and self.frame.commands.waiting.take_back():
            return  # a message waiting to be sent, back in the typing box (release 8.0)
        if code == wx.WXK_ESCAPE and plain and self.frame.several.discard():
            return  # kept Control+Enter lines thrown away (release 2.7)
        if code == wx.WXK_ESCAPE and plain and not event.ShiftDown() and self.escape_clears():
            return
        word_key = code == wx.WXK_BACK and event.ControlDown() and not event.AltDown()
        if word_key and not event.ShiftDown() and self.frame.settings.ctrl_backspace:
            self.delete_word()  # release 4.81
            return
        enter = code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER)
        if enter and plain and event.ShiftDown() and self.send_as_action():
            return
        if plain and not event.ShiftDown() and code in (wx.WXK_UP, wx.WXK_DOWN):
            box = self.frame.input_box
            line = self.history.older(box.GetValue()) if code == wx.WXK_UP else self.history.newer()
            if line is None:
                if code == wx.WXK_UP:
                    self.frame.review.speak_now("No older lines.")
                return
            box.SetValue(line)
            box.SetInsertionPointEnd()
            self.frame.review.speak_now(line or "Blank")
            return
        event.Skip()

    def finish_command(self, text: str, cursor: int) -> bool:
        """Tab on "/jo": "/join ", and Tab again the next command starting so (release 3.77)."""
        word = text[1:cursor].lower()
        self.choices = [f"/{name} " for name in command_names() if name.startswith(word)]
        self.choice = 0
        self.after = text[cursor:]
        if not self.choices:
            self.frame.review.speak_now(f"No command starts with /{word}.")
            return True
        return self.fill()

    def word_choices(self, text: str, cursor: int, conn: ServerConnection) -> list[str]:
        """Words of WORD_LONGEST or more letters people used in the place you are in,
        newest first, that finish the word before cursor (release 6.0). Only from
        MIN_TYPED letters typed, and never a word you typed out already."""
        before = text[:cursor]
        start = before.rfind(" ") + 1
        typed = before[start:]
        if len(typed) < MIN_TYPED or not conn.channel:
            return []
        key = typed.lower()
        found: list[str] = []
        for _, said, _ in reversed(conn.said_lines.get(irc_lower(conn.channel), ())):
            for word in WORD.findall(said):
                lowered = word.lower()
                long_enough = len(word) >= WORD_LONGEST and lowered != key
                if long_enough and lowered.startswith(key) and lowered not in (w.lower() for w in found):
                    found.append(word)
        return [before[:start] + word + " " for word in found[:MAX_WORDS]]

    def finish_channel(self, text: str, cursor: int, conn: ServerConnection) -> bool:
        """Tab on "#py": "#python ", from the channels you are in first, then the ones /list
        found; Tab again, the next (release 4.45)."""
        before = text[:cursor]
        start = before.rfind(" ") + 1
        word = irc_lower(before[start:])
        known = {irc_lower(name) for name in conn.joined}
        channels = [
            *conn.joined,
            *(c.name for c in conn.channel_list.channels if irc_lower(c.name) not in known),
        ]
        self.choices = [before[:start] + name + " " for name in channels if irc_lower(name).startswith(word)]
        self.choice = 0
        self.after = text[cursor:]
        if not self.choices:
            self.frame.review.speak_now(f"No channel starts with {before[start:]}.")
            return True
        return self.fill()

    def send_as_action(self) -> bool:
        """Shift+Enter sends what you typed as /me, if you chose that (release 4.67).
        True if it did. A command, starting with /, is left alone."""
        box = self.frame.input_box
        text = box.GetValue().strip()
        if not self.frame.settings.shift_enter_action or not text or text.startswith("/"):
            return False
        box.SetValue("/me " + text)
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        return True

    def delete_word(self) -> None:
        """Control+Backspace, if you chose it: delete the word before the cursor, or what
        is selected, and say what went (release 4.81). Without this, Windows puts an
        invisible character in the box instead."""
        box = self.frame.input_box
        text = box.GetValue()
        start, end = box.GetSelection()
        if start == end:
            start, end = word_before(text, end), end
        if start == end:
            self.frame.review.speak_now("Nothing before the cursor.")
            return
        box.SetValue(text[:start] + text[end:])
        box.SetInsertionPoint(start)
        self.frame.review.speak_now(f"Deleted {text[start:end].strip() or 'spaces'}.")

    def escape_clears(self) -> bool:
        """Escape empties the typing box, if you chose that; Up brings the text back
        (release 4.46). True if it did."""
        box = self.frame.input_box
        text = box.GetValue()
        if not self.frame.settings.escape_clears or not text:
            return False
        typed_kept.add_to_history(self.frame, text)
        box.SetValue("")
        self.frame.review.speak_now("Cleared. Up brings it back.")
        return True

    def tab(self) -> bool:
        """Finish a name. Returns False if there was no word to finish, so Tab moves on."""
        box = self.frame.input_box
        # Tab again, with nothing changed since: the next name. If the box was
        # changed some other way (cleared, or a name put in from the names list),
        # start again from what is there now.
        if self.choices and box.GetValue() == self.filled:
            self.choice = (self.choice + 1) % len(self.choices)
        else:
            text, cursor = box.GetValue(), box.GetInsertionPoint()
            if not text[:cursor] or text[:cursor].endswith(" "):
                return False
            if self.frame.settings.tab_commands and text.startswith("/") and " " not in text[:cursor]:
                return self.finish_command(text, cursor)  # release 3.77
            conn = self.frame.active
            word = text[:cursor].split(" ")[-1]
            if self.frame.settings.tab_channels and word[:1] in ("#", "&") and conn is not None:
                return self.finish_channel(text, cursor, conn)  # release 4.45
            if self.frame.settings.emoji_codes and word[:1] == ":" and word[1:2].isalnum():
                return self.finish_emoji(text, cursor, word)  # release 7.7
            names: list[str] = []
            if conn is not None:
                if conn.channel and conn.channel[:1] in ("#", "&"):
                    names = conn.members.nicks(conn.channel)
                    names = [n for n in names if irc_lower(n) != irc_lower(conn.nick)]
                names += [q for q in conn.queries if q not in names]
            self.choices = complete(text, cursor, names)
            if self.frame.settings.tab_words and conn is not None:  # release 6.0
                self.choices += [c for c in self.word_choices(text, cursor, conn) if c not in self.choices]
            self.choice = 0
            self.after = text[cursor:]
            if not self.choices:
                word = text[:cursor].split(" ")[-1]
                what = "name or word" if self.frame.settings.tab_words else "name"
                self.frame.review.speak_now(f"No {what} starts with {word}.")
                return True
        return self.fill()

    def finish_emoji(self, text: str, cursor: int, word: str) -> bool:
        """Tab on ":thu": ":thumbsup: ", and Tab again the next code starting so (release 7.7)."""
        start = text[:cursor][: -len(word)]
        self.choices = [f"{start}{code} " for code in emoji_support.code_choices(word)]
        self.choice = 0
        self.after = text[cursor:]
        if not self.choices:
            self.frame.review.speak_now(f"No emoji code starts with {word}.")
            return True
        return self.fill()

    def fill(self) -> bool:
        """Put the chosen name or command in the box, and say it."""
        box = self.frame.input_box
        finished = self.choices[self.choice]
        self.filled = finished + self.after
        box.SetValue(self.filled)
        box.SetInsertionPoint(len(finished))
        name = finished.rstrip(": ").split(" ")[-1] if not finished.startswith("/") else finished.strip()
        code = finished.rstrip().split(" ")[-1]
        if len(code) > 2 and code[0] == code[-1] == ":" and code[1:-1] in emoji_support.codes():
            name = f"{code} {emoji_support.codes()[code[1:-1]]}"  # an emoji code (release 7.7)
        many = f", {self.choice + 1} of {len(self.choices)}" if len(self.choices) > 1 else ""
        self.frame.review.speak_now(name + many)
        return True
