"""What you missed (release 2.5): Control+M, or /missed.

Every mention and private message since the program started is kept (the
newest MAX_KEPT), and the window lists them newest first, each read as
"bob in #python, 3 minutes ago: Apple, are you there?". Enter goes to that
place, and to that line in the messages if it is still there. Alt+C clears
the list.

Coming back: if you choose it in settings (Away tab, off at first), when
auto-away or /back marks you back, it says "While you were away: 3 mentions
and 2 private messages. Control M to read them.\""""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import wx

from simple_irc.network.whois_info import how_long
from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.alerts import who_said

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

MAX_KEPT = 500


def is_channel(place: str | None) -> bool:
    return bool(place) and place[:1] in "#&!+"  # pyright: ignore[reportOptionalSubscript]


@dataclass(frozen=True)
class MissedLine:
    shown: str  # the line as it was put in the messages
    when: datetime
    server: str  # the server's id
    server_name: str
    place: str | None  # the channel, or the person for a private message

    def describe(self, now: datetime, several: bool) -> str:
        """ "bob in #python, 3 minutes ago: Apple, are you there?"."""
        nick, words = who_said(self.shown)
        seconds = int((now - self.when).total_seconds())
        ago = "just now" if seconds < 60 else how_long(seconds) + " ago"
        on = f" on {self.server_name}" if several else ""
        who = nick or "Someone"
        where = f" in {self.place}{on}" if is_channel(self.place) else f", privately{on}"
        return f"{who}{where}, {ago}: {words}"


def summary(lines: list[MissedLine]) -> str:
    """ "3 mentions and 2 private messages", or "" for none."""
    mentions = sum(1 for line in lines if is_channel(line.place))
    private = len(lines) - mentions
    parts = []
    if mentions:
        parts.append(f"{mentions} mention{'s' if mentions != 1 else ''}")
    if private:
        parts.append(f"{private} private message{'s' if private != 1 else ''}")
    return " and ".join(parts)


class MissedDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the line to go to."""

    def __init__(self, parent: wx.Window | None, lines: list[MissedLine], several: bool) -> None:
        super().__init__(parent, title="What you missed")
        self.lines = list(reversed(lines))  # newest first
        self.chosen: MissedLine | None = None
        self.cleared = False
        now = datetime.now()
        self.list_label = wx.StaticText(self, label=self.label())
        self.list = wx.ListBox(
            self, choices=[line.describe(now, several) for line in self.lines], name="Missed", size=(560, 260)
        )
        self.go_button = wx.Button(self, label="&Go there")
        self.clear_button = wx.Button(self, label="&Clear the list")
        close = wx.Button(self, wx.ID_CANCEL, "Cl&ose")
        self.go_button.SetDefault()  # Enter in the list goes there
        self.go_button.Bind(wx.EVT_BUTTON, lambda event: self.go())
        self.list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.go())
        self.clear_button.Bind(wx.EVT_BUTTON, lambda event: self.clear())
        row = wx.BoxSizer(wx.HORIZONTAL)
        for button in (self.go_button, self.clear_button, close):
            row.Add(button, 0, wx.RIGHT, 8)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(self.list_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.show_state()

    def label(self) -> str:
        if not self.lines:
            return "&Missed: nothing"
        return f"&Missed, newest first: {summary(self.lines)}"

    def show_state(self) -> None:
        self.list_label.SetLabel(self.label())
        if self.lines:
            self.list.SetSelection(0)
        self.go_button.Enable(bool(self.lines))
        self.clear_button.Enable(bool(self.lines))
        (self.list if self.lines else self.FindWindowById(wx.ID_CANCEL)).SetFocus()

    def go(self) -> None:
        index = self.list.GetSelection()
        if index == wx.NOT_FOUND or index >= len(self.lines):
            return
        self.chosen = self.lines[index]
        self.EndModal(wx.ID_OK)

    def clear(self) -> None:
        self.cleared = True
        self.lines = []
        self.list.Clear()
        self.show_state()


class Missed:
    """The frame's list of mentions and private messages."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.lines: list[MissedLine] = []
        self.away_since: dict[str, int] = {}  # server id: how many lines there were when you went away

    def record(self, shown: str, when: datetime, source: ServerConnection | None, place: str | None) -> None:
        """A mention or private message was shown."""
        if source is None:
            return
        self.lines.append(MissedLine(shown, when, source.profile.id, source.name, place))
        if len(self.lines) > MAX_KEPT:
            drop = len(self.lines) - MAX_KEPT
            del self.lines[:drop]
            self.away_since = {server: max(0, count - drop) for server, count in self.away_since.items()}

    def away_changed(self, conn: ServerConnection, away: bool) -> None:
        """A server marked you away, or back. Safe to call from any thread."""
        wx.CallAfter(self.on_away_changed, conn, away)

    def on_away_changed(self, conn: ServerConnection, away: bool) -> None:
        server = conn.profile.id
        if away:
            self.away_since.setdefault(server, len(self.lines))
            return
        start = self.away_since.pop(server, None)
        if start is None or not self.frame.settings.missed_summary:
            return
        said = summary(self.lines[start:])
        if said:
            self.frame.add_message(f"While you were away: {said}. Control M to read them.", speak=True)

    def open(self) -> None:
        """Control+M, or /missed."""
        frame = self.frame
        dialog = MissedDialog(frame, self.lines, len(frame.connections) > 1)
        try:
            answer = dialog.ShowModal()
            if dialog.cleared:
                self.lines = []
                self.away_since = {server: 0 for server in self.away_since}
            chosen = dialog.chosen if answer == wx.ID_OK else None
        finally:
            dialog.Destroy()
            frame.input_box.SetFocus()
        if chosen is not None:
            self.go_to(chosen)

    def go_to(self, line: MissedLine) -> None:
        """Go to the line's place, and to the line in the messages if it is still there."""
        frame = self.frame
        conn = next((c for c in frame.connections if c.profile.id == line.server), None)
        if conn is None:
            frame.add_message(f"{line.server_name} is no longer in your servers.", speak=True)
            return
        if conn is not frame.servers.active:
            frame.servers.active = conn
        place = line.place
        known = {irc_lower(name) for name in (*conn.joined, *conn.queries)}
        said = ""
        if place and irc_lower(place) in known:
            conn.switch_to(place)
            frame.buffers.follow()
            said = "Now talking in " + frame.places.where(conn, place) + ". "
        index = self.find_line(line)
        if index is None:
            frame.review.speak_now(said + "That line is no longer in the messages.")
            return
        frame.messages.SetFocus()
        frame.messages.SetSelection(index)
        wx.CallAfter(frame.review.speak_now, said + frame.messages.GetString(index))

    def find_line(self, line: MissedLine) -> int | None:
        """Where the line is in the messages list now, newest first; None if gone."""
        frame = self.frame
        wanted = (line.shown, f"{line.when:%H:%M} {line.shown}")
        for index in range(frame.messages.GetCount() - 1, -1, -1):
            if frame.messages.GetString(index) in wanted:
                return index
        return None
