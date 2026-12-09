"""Saved messages (release 3.14).

Control+F11, or /savemessage, saves the line you are on in the message list
(Alt+M), or from anywhere else the newest line in it, to a list kept between
visits (saved_messages.py). It is also in the message list's Applications key
menu. Shift+F11, or /saved, opens the list, newest first: Copy (Alt+C, or
Enter) puts the message you are on on the clipboard, and Remove (Alt+R, or
Delete) takes it off the list. Nothing is said aloud into the message list, so
saving twice from the typing box saves the same line, not the word "Saved"."""

from __future__ import annotations

from datetime import datetime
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
    if item.where:
        line += f", in {item.where}"
    if item.saved:
        line += f", saved {item.saved}"
    return line


class SavedDialog(wx.Dialog):
    """The saved messages, newest first. Removing one saves the list at once."""

    def __init__(self, parent: wx.Window, items: list[SavedMessage]) -> None:
        super().__init__(parent, title=self.title_for(len(items)))
        self.items = list(reversed(items))  # newest first, as shown
        self.problem = False  # removing could not be saved

        label = wx.StaticText(self, label="&Saved messages, newest first")
        self.saved_list = wx.ListBox(self, name="Saved messages", size=(520, 300))
        self.saved_list.Set([list_line(item) for item in self.items])
        if self.items:
            self.saved_list.SetSelection(0)
        self.copy_button = wx.Button(self, label="&Copy")
        self.remove_button = wx.Button(self, label="&Remove")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.copy_button.SetDefault()  # Enter copies the message you are on
        self.copy_button.Bind(wx.EVT_BUTTON, lambda event: self.copy())
        self.remove_button.Bind(wx.EVT_BUTTON, lambda event: self.remove())
        self.saved_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.copy())
        self.saved_list.Bind(wx.EVT_KEY_DOWN, self.on_key)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.copy_button, 0, wx.RIGHT, 8)
        buttons.Add(self.remove_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.saved_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.saved_list.SetFocus()

    @staticmethod
    def title_for(count: int) -> str:
        return f"Saved messages, {count}"

    def on_key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() in (wx.WXK_DELETE, wx.WXK_NUMPAD_DELETE):
            self.remove()
        else:
            event.Skip()

    def copy(self) -> None:
        index = self.saved_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        if copy_to_clipboard(self.items[index].text):
            self.EndModal(wx.ID_OK)  # the main window says it was copied
        else:
            wx.MessageBox("The clipboard is busy. Try again.", "Saved messages", wx.OK, self)

    def remove(self) -> None:
        index = self.saved_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        del self.items[index]
        self.saved_list.Delete(index)
        if not saved_messages.store(list(reversed(self.items))):
            self.problem = True
        self.SetTitle(self.title_for(len(self.items)))
        if self.items:
            self.saved_list.SetSelection(min(index, len(self.items) - 1))
        else:
            self.EndModal(wx.ID_CANCEL)  # nothing left to show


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
            self.say("Your saved messages could not be saved after removing one.")
        elif copied:
            self.say("Copied.")
