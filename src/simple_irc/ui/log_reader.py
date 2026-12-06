"""Reading the chat logs in the program (release 1.9): Control+O, or /readlog.

The Logs window lists every log, newest first, each read as "#python on Libera,
yesterday, Friday 5 December 2026". Enter opens one in a read-only text box NVDA
reads line by line. Control+F (or Alt+S) searches every log for words and lists
where they were said; Enter on one opens that day at that line. /readlog #python
lists only that channel's logs. /logs still opens the folder.

Only files inside the logs folder are ever opened. A log is read up to
MAX_READ bytes, and the list only reads file names, so a year of logs opens
at once."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings import chat_logs

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_LOGS = 20000  # log files listed
MAX_READ = 4 * 1024 * 1024  # bytes of one log read
MAX_HITS = 500  # search results listed
LOG_NAME = re.compile(r"^(.+) (\d{4}-\d{2}-\d{2})\.txt$")
NO_LOGS = "There are no chat logs yet. Keep chat logs is in settings, on the Privacy tab."


@dataclass(frozen=True)
class LogFile:
    server: str
    place: str
    day: date
    path: Path

    def describe(self, today: date | None = None) -> str:
        """How it reads in the list: "#python on Libera, yesterday, Friday 5 December 2026"."""
        today = today or date.today()
        when = f"{self.day:%A} {self.day.day} {self.day:%B %Y}"
        if self.day == today:
            when = "today, " + when
        elif self.day == today - timedelta(days=1):
            when = "yesterday, " + when
        return f"{self.place} on {self.server}, {when}"


@dataclass(frozen=True)
class Hit:
    log: LogFile
    line: int  # counted from 0
    text: str

    def describe(self, today: date | None = None) -> str:
        return f"{self.log.describe(today)}: {self.text}"


def list_logs(folder: Path, place: str = "") -> list[LogFile]:
    """Every log in the folder, newest first; only one place's, if place is given."""
    wanted = chat_logs.safe_name(irc_lower(place)) if place else ""
    logs: list[LogFile] = []
    try:
        servers = sorted(p for p in folder.iterdir() if p.is_dir())
    except OSError:
        return []
    for server in servers:
        try:
            files = list(server.glob("*.txt"))
        except OSError:
            continue
        for path in files:
            match = LOG_NAME.match(path.name)
            if not match:
                continue
            name, day = match.groups()
            if wanted and name != wanted:
                continue
            try:
                when = datetime.strptime(day, "%Y-%m-%d").date()
            except ValueError:
                continue
            logs.append(LogFile(server.name, name, when, path))
            if len(logs) >= MAX_LOGS:
                break
    logs.sort(key=lambda log: (-log.day.toordinal(), log.server.lower(), log.place))
    return logs


def inside(path: Path, folder: Path) -> bool:
    """path is a file in folder, or a folder in it, and nowhere else."""
    try:
        return path.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def read_log(log: LogFile, folder: Path) -> list[str]:
    """A log's lines. Raises OSError if it cannot be read, or is not in the logs folder."""
    if not inside(log.path, folder):
        raise OSError("that file is not in the logs folder")
    with open(log.path, "rb") as file:
        data = file.read(MAX_READ + 1)
    lines = data[:MAX_READ].decode("utf-8", errors="replace").splitlines()
    if len(data) > MAX_READ:
        lines.append(
            f"(The rest of this log is not shown: only the first {MAX_READ // (1024 * 1024)} megabytes are.)"
        )
    return lines


def search(logs: list[LogFile], text: str, folder: Path) -> list[Hit]:
    """Lines with every word of text in them, in any case, newest log first."""
    words = text.lower().split()
    hits: list[Hit] = []
    if not words:
        return hits
    for log in logs:
        try:
            lines = read_log(log, folder)
        except OSError:
            continue
        for number, line in enumerate(lines):
            lower = line.lower()
            if all(word in lower for word in words):
                hits.append(Hit(log, number, line))
                if len(hits) >= MAX_HITS:
                    return hits
    return hits


class PickDialog(wx.Dialog):
    """A list to choose from: logs, or search results. Enter opens the one you are on."""

    def __init__(
        self, parent: wx.Window | None, title: str, label: str, items: list[str], search: bool
    ) -> None:
        super().__init__(parent, title=title)
        self.opened: int | None = None  # which was chosen, once ShowModal returns OK
        self.wants_search = False
        list_label = wx.StaticText(self, label=label)
        self.choices = wx.ListBox(self, choices=items, name=label.replace("&", ""), size=(640, 300))
        if items:
            self.choices.SetSelection(0)
        self.open_button = wx.Button(self, label="&Open")
        self.open_button.SetDefault()
        self.search_button = wx.Button(self, label="&Search every log...")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.search_button.Show(search)
        self.choices.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.open())
        self.open_button.Bind(wx.EVT_BUTTON, lambda event: self.open())
        self.search_button.Bind(wx.EVT_BUTTON, lambda event: self.ask_search())
        if search:
            find_id = self.find_id = wx.NewIdRef()  # kept, so wx does not give it out again
            self.Bind(wx.EVT_MENU, lambda event: self.ask_search(), id=find_id)
            self.SetAcceleratorTable(wx.AcceleratorTable([(wx.ACCEL_CTRL, ord("F"), find_id)]))
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.open_button, 0, wx.RIGHT, 8)
        buttons.Add(self.search_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(list_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.choices, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.choices.SetFocus()

    def open(self) -> None:
        index = self.choices.GetSelection()
        if index != wx.NOT_FOUND:
            self.opened = index
            self.EndModal(wx.ID_OK)

    def ask_search(self) -> None:
        self.wants_search = True
        self.EndModal(wx.ID_OK)


class LogViewDialog(wx.Dialog):
    """One log, read-only, with the cursor on the line wanted."""

    def __init__(self, parent: wx.Window | None, title: str, lines: list[str], line: int = 0) -> None:
        super().__init__(parent, title=title, style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
        text_label = wx.StaticText(self, label="&Log")
        self.text = wx.TextCtrl(
            self,
            value="\n".join(lines),
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP | wx.TE_RICH2,
            name="Log",
            size=(700, 400),
        )
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(text_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.text, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(self.close_button, 0, wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.go_to_line(line)
        self.text.SetFocus()

    def go_to_line(self, line: int) -> None:
        position = self.text.XYToPosition(0, max(line, 0))
        if position < 0:
            position = 0
        self.text.SetInsertionPoint(position)
        self.text.ShowPosition(position)


class LogReader:
    """Control+O, or /readlog [channel]."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def open(self, argument: str = "") -> None:
        folder = chat_logs.logs_folder()
        place = argument.strip().split(" ")[0] if argument.strip() else ""
        logs = list_logs(folder, place)
        if not logs:
            self.say(f"There are no chat logs for {place}." if place else NO_LOGS)
            return
        title = f"Logs of {place}" if place else "Chat logs"
        try:
            while True:
                dialog = PickDialog(
                    self.frame, title, "&Logs, newest first", [log.describe() for log in logs], search=True
                )
                try:
                    if dialog.ShowModal() != wx.ID_OK:
                        return
                    opened, wants_search = dialog.opened, dialog.wants_search
                finally:
                    dialog.Destroy()
                if wants_search:
                    self.search(logs, folder)
                elif opened is not None:
                    self.view(logs[opened], folder)
        finally:
            self.frame.input_box.SetFocus()

    def search(self, logs: list[LogFile], folder: Path) -> None:
        with wx.TextEntryDialog(self.frame, "Words to find in every log", "Search the logs") as asking:
            if asking.ShowModal() != wx.ID_OK:
                return
            text = asking.GetValue().strip()
        if not text:
            return
        with wx.BusyCursor():
            hits = search(logs, text, folder)
        if not hits:
            self.say(f"{text} is not in any log.")
            return
        many = f", the first {MAX_HITS}" if len(hits) >= MAX_HITS else ""
        label = f"&Found {len(hits)}{many}"
        while True:
            dialog = PickDialog(
                self.frame, f"{text} in the logs", label, [h.describe() for h in hits], search=False
            )
            try:
                if dialog.ShowModal() != wx.ID_OK or dialog.opened is None:
                    return
                hit = hits[dialog.opened]
            finally:
                dialog.Destroy()
            self.view(hit.log, folder, hit.line)

    def view(self, log: LogFile, folder: Path, line: int = 0) -> None:
        try:
            lines = read_log(log, folder)
        except OSError as error:
            self.say(f"That log could not be read: {error.strerror or error}.")
            return
        dialog = LogViewDialog(self.frame, log.describe(), lines or ["(This log is empty.)"], line)
        try:
            dialog.ShowModal()
        finally:
            dialog.Destroy()
