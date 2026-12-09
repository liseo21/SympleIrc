"""Saved messages (release 3.14).

Control+F11, or /savemessage, saves the line you are on in the message list
(Alt+M), or from anywhere else the newest line in it, to a list kept between
visits (saved_messages.py). It is also in the message list's Applications key
menu. Shift+F11, or /saved, opens the list, newest first: Copy (Alt+C, or
Enter) puts the message you are on on the clipboard, and Remove (Alt+R, or
Delete) takes it off the list. Nothing is said aloud into the message list, so
saving twice from the typing box saves the same line, not the word "Saved".

Release 3.21: Note (Alt+N) gives the message you are on a note of your own, read
with it in the list, and Find (Alt+F), after the list, shows only the messages
whose words, note or place have what you type.

Release 3.30: Export (Alt+X), or /exportsaved, writes the messages the list
shows, with their notes, to a text file you choose. /exportsaved and a file
name writes all of them there; a name without a folder is in Documents."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.settings import saved_messages
from simple_irc.settings.saved_messages import SavedMessage
from simple_irc.ui.buffers_support import ALL
from simple_irc.ui.links_support import copy_to_clipboard

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

SHORT = 80  # characters of a saved message said back to you


def short(text: str) -> str:
    return text if len(text) <= SHORT else text[: SHORT - 3].rstrip() + "..."


def list_line(item: SavedMessage) -> str:
    """How a saved message reads in the list: the message first, then where and when."""
    line = item.text
    if item.note:
        line += f", note: {item.note}"
    if item.where:
        line += f", in {item.where}"
    if item.saved:
        line += f", saved {item.saved}"
    return line


def matches(item: SavedMessage, words: str) -> bool:
    """Whether every word typed in Find is in the message, its note or where it was."""
    found = f"{item.text} {item.note} {item.where}".lower()
    return all(word in found for word in words.lower().split())


class SavedDialog(wx.Dialog):
    """The saved messages, newest first. Removing one, or changing its note, saves the
    list at once."""

    def __init__(self, parent: wx.Window, items: list[SavedMessage]) -> None:
        super().__init__(parent, title=self.title_for(len(items)))
        self.items = list(reversed(items))  # newest first, every one
        self.shown: list[int] = []  # which of them the list shows, after Find
        self.problem = False  # a change could not be saved

        label = wx.StaticText(self, label="&Saved messages, newest first")
        self.saved_list = wx.ListBox(self, name="Saved messages", size=(520, 300))
        find_label = wx.StaticText(self, label="&Find in them")
        self.find_box = wx.TextCtrl(self, name="Find in them")
        self.copy_button = wx.Button(self, label="&Copy")
        self.note_button = wx.Button(self, label="&Note...")
        self.remove_button = wx.Button(self, label="&Remove")
        self.export_button = wx.Button(self, label="E&xport...")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.copy_button.SetDefault()  # Enter copies the message you are on
        self.copy_button.Bind(wx.EVT_BUTTON, lambda event: self.copy())
        self.note_button.Bind(wx.EVT_BUTTON, lambda event: self.edit_note())
        self.remove_button.Bind(wx.EVT_BUTTON, lambda event: self.remove())
        self.export_button.Bind(wx.EVT_BUTTON, lambda event: self.export())
        self.saved_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.copy())
        self.saved_list.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.find_box.Bind(wx.EVT_TEXT, lambda event: self.fill())

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        for button in (self.copy_button, self.note_button, self.remove_button, self.export_button):
            buttons.Add(button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.saved_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(find_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.find_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.fill()
        self.saved_list.SetFocus()

    def fill(self, chosen: int | None = None) -> None:
        """Show the messages Find matches, on the one at index chosen of self.items if
        it is shown, else the first."""
        words = self.find_box.GetValue()
        self.shown = [index for index, item in enumerate(self.items) if matches(item, words)]
        self.saved_list.Set([list_line(self.items[index]) for index in self.shown])
        if self.shown:
            self.saved_list.SetSelection(self.shown.index(chosen) if chosen in self.shown else 0)

    def chosen(self) -> int | None:
        """The index in self.items of the message you are on, or None."""
        index = self.saved_list.GetSelection()
        return self.shown[index] if 0 <= index < len(self.shown) else None

    @staticmethod
    def title_for(count: int) -> str:
        return f"Saved messages, {count}"

    def on_key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
            self.remove()
        else:
            event.Skip()

    def copy(self) -> None:
        index = self.chosen()
        if index is None:
            return
        if copy_to_clipboard(self.items[index].text):
            self.EndModal(wx.ID_OK)  # the main window says it was copied
        else:
            wx.MessageBox("The clipboard is busy. Try again.", "Saved messages", wx.OK, self)

    def store(self) -> None:
        if not saved_messages.store(list(reversed(self.items))):
            self.problem = True

    def remove(self) -> None:
        index = self.chosen()
        if index is None:
            return
        position = self.saved_list.GetSelection()
        del self.items[index]
        self.store()
        self.SetTitle(self.title_for(len(self.items)))
        if not self.items:
            self.EndModal(wx.ID_CANCEL)  # nothing left to show
            return
        self.fill()
        if self.shown:
            self.saved_list.SetSelection(min(position, len(self.shown) - 1))

    def ask_note(self, note: str) -> str | None:
        """Asks for the note. None if cancelled."""
        dialog = wx.TextEntryDialog(
            self, "Your note for this message. Leave it empty to take the note away.", "Note", note
        )
        try:
            return dialog.GetValue() if dialog.ShowModal() == wx.ID_OK else None
        finally:
            dialog.Destroy()

    def edit_note(self) -> None:
        """Note... (Alt+N): give the message you are on a note, change it, or take it away."""
        index = self.chosen()
        if index is None:
            return
        note = self.ask_note(self.items[index].note)
        if note is not None:
            self.items[index] = replace(
                self.items[index], note=" ".join(note.split())[: saved_messages.MAX_NOTE]
            )
            self.store()
            self.fill(index)
        self.saved_list.SetFocus()

    def choose_file(self) -> str:
        """Asks where to write them. "" if cancelled."""
        with wx.FileDialog(
            self,
            "Export the saved messages to",
            defaultDir=str(Path.home() / "Documents"),
            defaultFile=EXPORT_NAME,
            wildcard="Text files (*.txt)|*.txt",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dialog:
            return dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else ""

    def export(self) -> None:
        """Export... (Alt+X): the messages the list shows, newest first, to a text file."""
        chosen = [self.items[index] for index in self.shown]
        if not chosen:
            wx.MessageBox("There are no messages in the list to export.", "Saved messages", wx.OK, self)
            return
        path = self.choose_file()
        if path:
            told = write_export(chosen, path)
            wx.MessageBox(told, "Saved messages", wx.OK, self)
        self.saved_list.SetFocus()


EXPORT_NAME = "Saved messages.txt"


def write_export(items: list[SavedMessage], path: str) -> str:
    """Write the export, and say what happened."""
    target = Path(path)
    try:
        if target.suffix.lower() != ".txt":
            target = target.with_name(target.name + ".txt")
        saved_messages.export(items, target)
    except OSError as error:
        return f"The messages could not be written to {target}: {error.strerror or error}"
    except ValueError:
        return f"{path} is not a file name that can be used."
    count = f"{len(items)} message{'' if len(items) == 1 else 's'}"
    return f"Exported {count} to {target}."


class SavedMessages:
    """Control+F11 and Shift+F11."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    def line_index(self) -> int | None:
        """The line to save: the one the message list's menu is for, or the one you are
        on in the message list, or else the newest."""
        listbox = self.frame.messages
        count = listbox.GetCount()
        menu_line = self.frame.message_choice.menu_line
        if menu_line is not None:
            index = menu_line
        elif wx.Window.FindFocus() is listbox:
            index = listbox.GetSelection()
        else:
            index = count - 1
        return index if 0 <= index < count else None

    def on_message_list(self) -> bool:
        """Whether you are on a line of the message list, or its menu is open (for /cite)."""
        return self.frame.message_choice.menu_line is not None or wx.Window.FindFocus() is self.frame.messages

    def chosen_text(self) -> str:
        """The text of the line line_index() picks, or "" (for /cite, release 3.53)."""
        index = self.line_index()
        return self.frame.messages.GetString(index).strip() if index is not None else ""

    def where(self, index: int) -> str:
        """Where the line came from, if that is known."""
        frame = self.frame
        ref = frame.line_refs[index] if index < len(frame.line_refs) else None
        if ref is not None:
            conn = frame.buffers.connection(ref.server)
            return f"{conn.name}, {ref.place}" if conn is not None else ref.place
        buffers = frame.buffers
        if buffers.enabled and buffers.shown != ALL:
            return buffers.label(buffers.buffer(buffers.shown))
        return ""

    def save(self) -> None:
        """/savemessage (Control+F11)."""
        index = self.line_index()
        if index is None:
            self.say("There is no message to save yet.")
            return
        text = self.frame.messages.GetString(index).strip()
        if not text:
            self.say("That line is empty.")
            return
        where = self.where(index)
        items = saved_messages.load()
        if any(item.text == text and item.where == where for item in items):
            self.say("That message is already saved. Shift+F11 lists them.")
            return
        items.append(SavedMessage(text[: saved_messages.MAX_TEXT], where, f"{datetime.now():%Y-%m-%d %H:%M}"))
        if saved_messages.store(items):
            self.say(f"Saved: {short(text)}")
        else:
            self.say("The message could not be saved.")

    def export(self, argument: str) -> None:
        """/exportsaved [file]: all your saved messages, newest first, to a text file."""
        items = list(reversed(saved_messages.load()))
        if not items:
            self.say("You have no saved messages. Control+F11 saves the message you are on.")
            return
        text = argument.strip().strip('"')
        if text:
            path = Path(text)
            path = path if path.is_absolute() else Path.home() / "Documents" / path
        else:
            with wx.FileDialog(
                self.frame,
                "Export the saved messages to",
                defaultDir=str(Path.home() / "Documents"),
                defaultFile=EXPORT_NAME,
                wildcard="Text files (*.txt)|*.txt",
                style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
            ) as dialog:
                if dialog.ShowModal() != wx.ID_OK:
                    return
                path = Path(dialog.GetPath())
        self.say(write_export(items, str(path)))

    def open(self) -> None:
        """/saved (Shift+F11)."""
        items = saved_messages.load()
        if not items:
            self.say("You have no saved messages. Control+F11 saves the message you are on.")
            return
        dialog = SavedDialog(self.frame, items)
        copied = dialog.ShowModal() == wx.ID_OK
        problem = dialog.problem
        dialog.Destroy()
        if problem:
            self.say("Your saved messages could not be saved after changing them.")
        elif copied:
            self.say("Copied.")
