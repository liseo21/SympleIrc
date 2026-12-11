"""Key help (release 6.9) and what is new (release 7.0).

/keyhelp     Control+Shift+6: while it is on, each key you press says what it
             does instead of doing it, like NVDA's input help. Escape, or
             Control+Shift+6 again, turns it off.
/whatsnew    says what is new in the version you have, from the release notes
             that come with the program (RELEASE-NOTES.txt)."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.app_info import VERSION
from simple_irc.settings.key_bindings import key_table, spoken_key
from simple_irc.settings.paths import program_folder
from simple_irc.ui.actions import ACTIONS
from simple_irc.ui.shortcuts import KEY_CODES

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

NOTES_FILE = "RELEASE-NOTES.txt"
ONLY_MODIFIERS = {wx.WXK_CONTROL, wx.WXK_SHIFT, wx.WXK_ALT, wx.WXK_WINDOWS_LEFT, wx.WXK_WINDOWS_RIGHT}
OTHER_KEYS: dict[int, str] = {
    wx.WXK_ESCAPE: "Escape",
    wx.WXK_UP: "Up",
    wx.WXK_DOWN: "Down",
    wx.WXK_LEFT: "Left",
    wx.WXK_RIGHT: "Right",
    wx.WXK_HOME: "Home",
    wx.WXK_END: "End",
    wx.WXK_SPACE: "Space",
    wx.WXK_BACK: "Backspace",
    wx.WXK_INSERT: "Insert",
    wx.WXK_WINDOWS_MENU: "Applications",
}
KEY_NAMES: dict[int, str] = {int(code): name for name, code in KEY_CODES.items()} | OTHER_KEYS
TURNS_OFF = "Escape"


def key_of(event: wx.KeyEvent) -> str | None:
    """The key pressed, written as the key table writes it ("Ctrl+Shift+J"), or None
    for a Control, Shift or Alt key on its own."""
    code = event.GetKeyCode()
    if code in ONLY_MODIFIERS:
        return None
    if code in KEY_NAMES:
        name = KEY_NAMES[code]
    elif 0 < code < 128 and chr(code).isalnum():
        name = chr(code).upper()
    elif code == ord(","):
        name = ","
    else:
        name = f"key {code}"
    mods = [m for m, down in (("Ctrl", event.ControlDown()), ("Alt", event.AltDown())) if down]
    if event.ShiftDown():
        mods.append("Shift")
    return "+".join([*mods, name])


def command_of(frame: MainFrame, key: str) -> str:
    """The command a key runs now, or "" if none. Keys in a group that is off do not count."""
    settings = frame.settings
    off = {
        name for name, on in (("repeat", settings.repeat_shortcuts), ("window", settings.buffers)) if not on
    }
    for table_key, command, group in key_table(settings.key_bindings):
        if table_key == key and group not in off:
            return command
    return ""


def describe(frame: MainFrame, key: str) -> str:
    """What a key does, in words: "Control+Shift+4: Put the name ... (/namelast)"."""
    command = command_of(frame, key)
    spoken = spoken_key(key)
    if not command:
        return f"{spoken}: no command of its own."
    described = dict(ACTIONS).get(command)
    return f"{spoken}: {described} ({command})" if described else f"{spoken}: {command}"


def toggle(frame: MainFrame) -> None:
    """/keyhelp: key help on, or off again."""
    frame.key_help = not frame.key_help
    if frame.key_help:
        frame.review.speak_now("Key help on. Each key says what it does. Escape turns it off.")
    else:
        frame.review.speak_now("Key help off.")


def on_key(frame: MainFrame, event: wx.KeyEvent) -> bool:
    """While key help is on: say what the key does. True if the key was used up."""
    key = key_of(event)
    if key is None or key == "Alt+F4":
        return False
    if key == TURNS_OFF or command_of(frame, key) == "/keyhelp":
        toggle(frame)
        return True
    frame.review.speak_now(describe(frame, key))
    return True


def notes_path() -> Path:
    """RELEASE-NOTES.txt beside SimpleIRC.exe, or in the source folder."""
    folder = program_folder()
    return (folder if folder is not None else Path(__file__).resolve().parents[3]) / NOTES_FILE


def whats_new(text: str, version: str = VERSION) -> str:
    """The "NEW IN" part of the release notes for version, as one spoken line."""
    lines = text.splitlines()
    heading = f"NEW IN {version}"
    if heading not in lines:
        return ""
    items: list[str] = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith("NEW IN"):
            break
        if line.startswith("- "):
            items.append(line[2:].strip())
        elif line.strip() and items:
            items[-1] += " " + line.strip()
    return f"New in {version}: " + " ".join(items) if items else ""


def say_whats_new(frame: MainFrame) -> None:
    """/whatsnew."""
    try:
        said = whats_new(notes_path().read_text(encoding="utf-8"))
    except OSError:
        said = ""
    frame.review.speak_now(said or f"The release notes for {VERSION} could not be found.")
