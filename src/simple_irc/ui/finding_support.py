"""Finding things again in the message list: Control+F (or /find) searches it,
F3 finds the next older match and Shift+F3 the next newer one, and Control+T
says when the line you are on arrived. /logs opens the chat logs folder."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

import wx

from simple_irc.settings.chat_logs import logs_folder
from simple_irc.settings.paths import open_folder

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def find_index(lines: list[str], query: str, start: int, direction: int) -> tuple[int, bool] | None:
    """Where query next appears, going from start (not included) older (-1) or
    newer (+1), and whether the search went round the end to find it.
    Capitals do not matter. None if it is not anywhere."""
    wanted = query.casefold()
    count = len(lines)
    for step in range(1, count + 1):
        index = start + direction * step
        wrapped = not 0 <= index < count
        index %= count
        if wanted in lines[index].casefold():
            return index, wrapped
    return None


def how_long_ago(when: datetime, now: datetime) -> str:
    """When something arrived, said the short way: "14:05:32, 3 minutes ago"."""
    seconds = int((now - when).total_seconds())
    day = "" if when.date() == now.date() else f" on {when:%d %B %Y}".replace(" 0", " ")
    said = f"{when:%H:%M:%S}{day}"
    if seconds < 60:
        return said + ", just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{said}, {minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 24:
        rest = minutes % 60
        extra = f" and {rest} minute{'s' if rest != 1 else ''}" if rest else ""
        return f"{said}, {hours} hour{'s' if hours != 1 else ''}{extra} ago"
    return said


class Finding:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.query = ""  # what you searched for last, which F3 finds again

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    def lines(self) -> list[str]:
        listbox = self.frame.messages
        return [listbox.GetString(i) for i in range(listbox.GetCount())]

    # ---- searching ----------------------------------------------------------------

    def ask(self) -> None:
        """Control+F: ask what to find, then find it, going older from where you are."""
        frame = self.frame
        dialog = wx.TextEntryDialog(frame, "Find in the messages:", "Find", self.query)
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return
            text = dialog.GetValue()
        finally:
            dialog.Destroy()
        if text.strip():
            self.find(text)

    def find(self, text: str) -> None:
        """/find text: find it, going older from the line you are on, or from the newest."""
        if not text.strip():
            self.ask()  # /find on its own does what Control+F does
            return
        self.query = text.strip()
        self.next(-1)

    def next(self, direction: int) -> None:
        """F3 (older, -1) and Shift+F3 (newer, +1): the next match for what you searched for."""
        if not self.query:
            self.say("Nothing to find yet. Press Control F to search the messages.")
            return
        listbox = self.frame.messages
        lines = self.lines()
        chosen = listbox.GetSelection()
        if chosen == wx.NOT_FOUND:
            chosen = len(lines) if direction < 0 else -1  # start from the newest end
        found = find_index(lines, self.query, chosen, direction)
        if found is None:
            self.say(f"Not found: {self.query}.")
            return
        index, wrapped = found
        listbox.SetFocus()
        listbox.SetSelection(index)
        note = ""
        if index == chosen:
            note = "The only match. "
        elif wrapped:
            note = "Started again from the newest. " if direction < 0 else "Started again from the oldest. "
        # After the list has had focus, so this is heard instead of the list's own announcement.
        wx.CallAfter(self.say, note + lines[index])

    # ---- when a line arrived --------------------------------------------------------------

    def say_time(self) -> None:
        """Control+T: when the line you are on arrived. That is the line chosen in
        the message list if you are there, else the line you last stepped to with
        Control and the arrow keys, else the newest line."""
        frame = self.frame
        listbox = frame.messages
        review = frame.review
        when = None
        chosen = listbox.GetSelection()
        if wx.Window.FindFocus() is listbox and chosen != wx.NOT_FOUND and chosen < len(frame.line_times):
            when = frame.line_times[chosen]
        elif (
            review.last_step == "all"
            and review.review_pos is not None
            and review.review_pos < len(review.all_times)
        ):
            when = review.all_times[review.review_pos]
        elif (
            review.last_step == "chat"
            and review.chat_pos is not None
            and review.chat_pos < len(review.history_times)
        ):
            when = review.history_times[review.chat_pos]
        elif frame.line_times:
            when = frame.line_times[-1]
        if when is None:
            self.say("Nothing here yet.")
            return
        self.say("Arrived at " + how_long_ago(when, datetime.now()) + ".")

    # ---- the logs folder ------------------------------------------------------------------

    def open_logs(self, event: wx.CommandEvent | None = None) -> None:
        """/logs, and the File menu: open the chat logs folder."""
        folder = logs_folder()
        note = "" if self.frame.settings.chat_logs else " Chat logs are off; switch them on in settings."
        try:
            folder.mkdir(parents=True, exist_ok=True)
            open_folder(folder)
        except Exception:
            self.frame.add_message(f"The chat logs folder is {folder}.{note}", speak=True)
            return
        if note:
            self.frame.add_message(note.strip(), speak=True)
