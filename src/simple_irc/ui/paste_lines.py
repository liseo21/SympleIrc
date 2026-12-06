"""Sending several lines (release 2.7).

Pasting: with "Ask before sending several pasted lines" ticked in settings
(Window tab, off at first), pasting text of more than one line into the typing
box asks first: "Send 12 lines to #python?", with Send, Send as one line, and
Cancel. Without it, only the first line is pasted, as before. Pasted lines are
always sent as messages, never run as commands, and go out at a pace that does
not get you thrown off for flooding (send_pacer.py).

Control+Enter, or /addline: keeps the line you have typed and empties the box
for the next. Enter then sends them all, one after another; Escape in the
typing box throws the kept lines away."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_LINES = 100  # the most lines sent from one paste


def clipboard_text() -> str:
    """The text on the clipboard, or "" if there is none."""
    data = wx.TextDataObject()
    if not wx.TheClipboard.Open():
        return ""
    try:
        return data.GetText() if wx.TheClipboard.GetData(data) else ""
    finally:
        wx.TheClipboard.Close()


def lines_of(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


class PasteDialog(wx.Dialog):
    """After ShowModal, choice is "lines", "one" or "" for cancel."""

    def __init__(self, parent: wx.Window | None, lines: list[str], target: str) -> None:
        super().__init__(parent, title=f"Send {len(lines)} lines to {target}?")
        self.choice = ""
        label = wx.StaticText(self, label=f"&Lines to send to {target}")
        self.list = wx.ListBox(self, choices=lines, name=f"Lines to send to {target}", size=(520, 180))
        self.list.SetSelection(0)
        self.send_button = wx.Button(self, label=f"&Send {len(lines)} lines")
        self.one_button = wx.Button(self, label="Send as &one line")
        cancel = wx.Button(self, wx.ID_CANCEL, "Cancel")
        self.send_button.SetDefault()
        self.send_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("lines"))
        self.one_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("one"))
        row = wx.BoxSizer(wx.HORIZONTAL)
        for button in (self.send_button, self.one_button, cancel):
            row.Add(button, 0, wx.RIGHT, 8)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.send_button.SetFocus()

    def choose(self, choice: str) -> None:
        self.choice = choice
        self.EndModal(wx.ID_OK)


class SeveralLines:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.kept: list[str] = []  # lines kept with Control+Enter, waiting for Enter

    # ---- pasting ----------------------------------------------------------------

    def on_paste(self, event: wx.ClipboardTextEvent) -> None:
        if not self.frame.settings.ask_paste:
            event.Skip()
            return
        lines = lines_of(clipboard_text())
        if len(lines) < 2:
            event.Skip()  # one line pastes as usual
            return
        self.ask(lines[:MAX_LINES])

    def ask(self, lines: list[str]) -> None:
        frame = self.frame
        conn = frame.servers.active
        target = conn.channel if conn is not None else None
        if not target:
            frame.review.speak_now("Those lines were not pasted: go to a channel or conversation first.")
            return
        dialog = PasteDialog(frame, lines, target)
        try:
            dialog.ShowModal()
            choice = dialog.choice
        finally:
            dialog.Destroy()
            frame.input_box.SetFocus()
        if choice == "lines":
            frame.commands.send_lines(lines)
        elif choice == "one":
            frame.commands.send_lines([" ".join(lines)])

    # ---- Control+Enter ------------------------------------------------------------

    def add_line(self) -> None:
        """Control+Enter, or /addline: keep what is typed, for Enter to send with the rest."""
        box = self.frame.input_box
        text = box.GetValue().strip()
        if not text:
            waiting = f" {len(self.kept)} kept, waiting for Enter." if self.kept else ""
            self.frame.review.speak_now("Type a line first." + waiting)
            return
        self.kept.append(text)
        box.Clear()
        self.frame.review.speak_now(
            f"Line {len(self.kept)} kept. Type the next; Enter sends them all, Escape throws them away."
        )

    def take(self) -> list[str]:
        kept, self.kept = self.kept, []
        return kept

    def discard(self) -> bool:
        """Escape in the typing box. True if there were kept lines to throw away."""
        if not self.kept:
            return False
        count = len(self.kept)
        self.kept = []
        self.frame.review.speak_now(f"{count} kept line{'s' if count != 1 else ''} thrown away.")
        return True
