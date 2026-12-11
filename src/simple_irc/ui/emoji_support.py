"""Emoji (releases 7.1 to 7.4). The names come from Python's own Unicode list, so
nothing is downloaded.

  Control+Shift+7, /emoji   a list of emoji to search by name; Enter puts the
                            chosen one in the typing box, where the cursor is
  /emoji smile              puts the best match straight in the typing box
  :smile:                   in a message you send, turned into the emoji, if
                            you chose that (Keys tab)
  emoji names               the program's own speech says "grinning face" for
                            the emoji, if you chose that (Speech tab)

The emoji you used last come first in the list, and are kept (release 7.5).
Shift+F2's reactions offer "Other emoji", and /react takes a name, such as
/react fire (release 7.6). Tab finishes :thu to :thumbsup: (release 7.7)."""

from __future__ import annotations

import re
import unicodedata
from functools import cache
from typing import TYPE_CHECKING

import wx

from simple_irc.settings.settings_store import MAX_RECENT_EMOJI

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

RANGES = (
    (0x1F300, 0x1F5FF),  # symbols and pictures
    (0x1F600, 0x1F64F),  # faces
    (0x1F680, 0x1F6FF),  # travel
    (0x1F900, 0x1F9FF),  # more faces, people and things
    (0x1FA70, 0x1FAFF),
    (0x2600, 0x27BF),  # older symbols, such as the sun and the tick
)
EXTRA = "⭐⭕‼⁉™ℹ⌚⌛⏰⏳"
SKIN_TONES = {
    "\U0001f3fb": "light skin tone",
    "\U0001f3fc": "medium-light skin tone",
    "\U0001f3fd": "medium skin tone",
    "\U0001f3fe": "medium-dark skin tone",
    "\U0001f3ff": "dark skin tone",
}
JOINERS = {"️": "", "︎": "", "‍": " "}  # parts of an emoji that are not said
# Short codes people often type, as on Slack, Discord and GitHub: these come first in the list.
COMMON = (
    ("smile", "😄"),
    ("grin", "😁"),
    ("joy", "😂"),
    ("rofl", "🤣"),
    ("laughing", "😆"),
    ("slightly_smiling_face", "🙂"),
    ("wink", "😉"),
    ("blush", "😊"),
    ("heart_eyes", "😍"),
    ("kissing_heart", "😘"),
    ("sunglasses", "😎"),
    ("thinking", "🤔"),
    ("upside_down", "🙃"),
    ("sweat_smile", "😅"),
    ("cry", "😢"),
    ("sob", "😭"),
    ("angry", "😠"),
    ("scream", "😱"),
    ("sleeping", "😴"),
    ("hugs", "🤗"),
    ("shrug", "🤷"),
    ("facepalm", "🤦"),
    ("thumbsup", "👍"),
    ("+1", "👍"),
    ("thumbsdown", "👎"),
    ("-1", "👎"),
    ("clap", "👏"),
    ("wave", "👋"),
    ("pray", "🙏"),
    ("ok_hand", "👌"),
    ("muscle", "💪"),
    ("heart", "❤️"),
    ("broken_heart", "💔"),
    ("fire", "🔥"),
    ("100", "💯"),
    ("tada", "🎉"),
    ("eyes", "👀"),
    ("star", "⭐"),
    ("sparkles", "✨"),
    ("white_check_mark", "✅"),
    ("x", "❌"),
    ("warning", "⚠️"),
    ("coffee", "☕"),
    ("sunny", "☀️"),
    ("rocket", "🚀"),
    ("bug", "🐛"),
    ("cat", "🐱"),
    ("dog", "🐶"),
    ("pizza", "🍕"),
    ("cake", "🎂"),
    ("beer", "🍺"),
)
MAX_CODES = 20  # most codes Tab goes through
CODE = re.compile(r":([a-z0-9_+\-]+):", re.IGNORECASE)
SPACES = re.compile(r" {2,}")


def name_of(char: str) -> str:
    """An emoji's name in words, "grinning face", or "" if it has none."""
    base = char.replace("️", "")
    if len(base) != 1:
        return ""
    return unicodedata.name(base, "").lower()


@cache
def emoji_list() -> tuple[tuple[str, str, str], ...]:
    """Every emoji: (its name, its short code or "", the emoji), common ones first."""
    common: dict[str, str] = {}
    for code, char in COMMON:
        common.setdefault(char, code)
    found = [(name_of(char), code, char) for char, code in common.items()]
    seen = set(common) | {char.replace("️", "") for char in common}
    for start, end in RANGES:
        for point in range(start, end + 1):
            char = chr(point)
            if char not in seen and char not in SKIN_TONES and name_of(char):
                found.append((name_of(char), "", char))
    found += [(name_of(char), "", char) for char in EXTRA if char not in seen and name_of(char)]
    return tuple(found)


@cache
def codes() -> dict[str, str]:
    """Every short code: the common ones, and each emoji's name with _ for spaces."""
    found = {name.replace(" ", "_").replace("-", "_"): char for name, _, char in emoji_list()}
    found |= {code: char for code, char in COMMON}
    return found


@cache
def names() -> dict[str, str]:
    """Each emoji, without its variation mark, and its name."""
    return {char.replace("️", ""): name for name, _, char in emoji_list()}


def described(item: tuple[str, str, str]) -> str:
    """How an emoji is read in the list: "grinning face with smiling eyes, :smile:, 😄"."""
    name, code, char = item
    return f"{name}, :{code}:, {char}" if code else f"{name}, {char}"


def search(text: str, recent: tuple[str, ...] = ()) -> list[tuple[str, str, str]]:
    """The emoji with every word of text in their name or code: an exact code first,
    then the ones in recent, newest first (release 7.5), then the rest."""
    words = text.casefold().replace(":", " ").split()
    found = [item for item in emoji_list() if all(word in f"{item[0]} {item[1]}" for word in words)]
    if recent:
        order = {char.replace("\ufe0f", ""): place for place, char in enumerate(recent)}
        found.sort(key=lambda item: order.get(item[2].replace("\ufe0f", ""), len(order)))
    exact = codes().get("_".join(words))
    if exact:
        found.sort(key=lambda item: item[2] != exact)
    return found


def from_codes(text: str) -> str:
    """text with :smile: and the like turned into emoji; unknown ones are left alone."""
    return CODE.sub(lambda match: codes().get(match.group(1).lower(), match.group(0)), text)


def say_names(text: str) -> str:
    """text with each emoji said by name: "hi 😀" is "hi grinning face"."""
    if text.isascii():
        return text
    table = names()
    out: list[str] = []
    for char in text:
        if char in JOINERS:
            out.append(JOINERS[char])
        elif char in SKIN_TONES:
            out.append(f" {SKIN_TONES[char]} ")
        elif char in table:
            out.append(f" {table[char]} ")
        else:
            out.append(char)
    return SPACES.sub(" ", "".join(out)).strip()


def used(frame: MainFrame, char: str) -> None:
    """Remember an emoji you used, newest first, for the top of the list."""
    recent = (char, *(c for c in frame.settings.recent_emoji if c != char))[:MAX_RECENT_EMOJI]
    if recent != frame.settings.recent_emoji:
        frame.change_settings(recent_emoji=recent)


def code_choices(word: str) -> list[str]:
    """Tab on ":thu": the codes that start so, the common ones first (release 7.7)."""
    typed = word[1:].lower()
    if not typed:
        return []
    common = [code for code, _ in COMMON if code.startswith(typed)]
    rest = sorted(code for code in codes() if code.startswith(typed) and code not in common)
    return [f":{code}:" for code in (common + rest)[:MAX_CODES]]


def find_one(frame: MainFrame, words: str) -> tuple[str, str, str] | None:
    """The best match for words, the emoji you used lately first."""
    found = search(words, frame.settings.recent_emoji)
    return found[0] if found else None


def choose(frame: MainFrame) -> str:
    """The emoji list, for something other than the typing box: the emoji, or ""."""
    dialog = EmojiDialog(frame, recent=frame.settings.recent_emoji)
    try:
        chosen = dialog.chosen if dialog.ShowModal() == wx.ID_OK else None
    finally:
        dialog.Destroy()
    if chosen is None:
        return ""
    used(frame, chosen[2])
    return chosen[2]


def put_in(frame: MainFrame, item: tuple[str, str, str]) -> None:
    """The emoji into the typing box, where the cursor is."""
    used(frame, item[2])
    box = frame.input_box
    box.WriteText(item[2])
    box.SetFocus()
    frame.review.speak_now(f"{item[0]} put in the typing box.")


class EmojiDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the emoji."""

    def __init__(self, parent: wx.Window | None, text: str = "", recent: tuple[str, ...] = ()) -> None:
        super().__init__(parent, title="Emoji")
        self.recent = recent
        self.found: list[tuple[str, str, str]] = []
        self.chosen: tuple[str, str, str] | None = None
        search_label = wx.StaticText(self, label="&Search for an emoji")
        self.search_box = wx.TextCtrl(self, value=text, style=wx.TE_PROCESS_ENTER, name="Search for an emoji")
        self.list_label = wx.StaticText(self, label="&Emoji")
        self.emoji_list = wx.ListBox(self, name="Emoji", size=(480, 300))
        self.put_button = wx.Button(self, label="&Put in")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.put_button.SetDefault()
        self.search_box.Bind(wx.EVT_TEXT, lambda event: self.show_found())
        self.search_box.Bind(wx.EVT_TEXT_ENTER, lambda event: self.put())
        self.search_box.Bind(wx.EVT_KEY_DOWN, self.on_search_key)
        self.emoji_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.put())
        self.put_button.Bind(wx.EVT_BUTTON, lambda event: self.put())
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.put_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(search_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.search_box, 0, wx.EXPAND | wx.ALL, 10)
        sizer.Add(self.list_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.emoji_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.show_found()
        self.search_box.SetFocus()
        self.search_box.SetInsertionPointEnd()

    def show_found(self) -> None:
        self.found = search(self.search_box.GetValue(), self.recent)
        self.emoji_list.Set([described(item) for item in self.found])
        if self.found:
            self.emoji_list.SetSelection(0)
        count = len(self.found)
        if not self.search_box.GetValue().strip():
            label = f"&Emoji: all {count}"
        elif count == 0:
            label = "&Emoji: none match"
        else:
            label = f"&Emoji: {count} match" + ("es" if count != 1 else "")
        self.list_label.SetLabel(label)
        self.put_button.Enable(bool(self.found))

    def on_search_key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() == wx.WXK_DOWN and self.found:
            self.emoji_list.SetFocus()
        else:
            event.Skip()

    def put(self) -> None:
        index = self.emoji_list.GetSelection()
        if index == wx.NOT_FOUND or index >= len(self.found):
            return
        self.chosen = self.found[index]
        self.EndModal(wx.ID_OK)


def emoji_command(frame: MainFrame, argument: str) -> None:
    """/emoji opens the list; /emoji and a word puts the best match in the typing box."""
    words = argument.strip()
    if words:
        found = find_one(frame, words)
        if found is None:
            frame.review.speak_now(f"No emoji called {words}. Control+Shift+7 opens the list.")
            return
        put_in(frame, found)
        return
    dialog = EmojiDialog(frame, recent=frame.settings.recent_emoji)
    try:
        chosen = dialog.chosen if dialog.ShowModal() == wx.ID_OK else None
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    if chosen is not None:
        put_in(frame, chosen)
