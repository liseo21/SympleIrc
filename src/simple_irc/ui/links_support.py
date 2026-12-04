"""Collecting the links people post, and bringing them up, copying them and
opening them. Copying is the safe default. Opening a link is always your choice."""

from __future__ import annotations

import time
import webbrowser
from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.links import LinkRecord, domain_of, is_openable, lookalike
from simple_irc.ui.links_dialog import LinksDialog

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_LINKS = 200


def copy_to_clipboard(text: str) -> bool:
    """Put text on the clipboard. Returns True if it worked."""
    for _ in range(3):  # another program may be using the clipboard for a moment
        clipboard = wx.TheClipboard
        if clipboard.Open():
            try:
                clipboard.SetData(wx.TextDataObject(text))
                clipboard.Flush()  # keeps it there even after this program closes
            finally:
                clipboard.Close()
            return True
        time.sleep(0.05)
    return False


class LinkList:
    """The links people have posted, newest first."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.records: list[LinkRecord] = []

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def add(self, urls: list[str], nick: str, where: str, server: str) -> None:
        """Remember links that were just posted. Safe to call from any thread."""
        wx.CallAfter(self.remember, urls, nick, where, server)

    def remember(self, urls: list[str], nick: str, where: str, server: str) -> None:
        stamp = time.strftime("%H:%M")
        for url in urls:
            self.records = [r for r in self.records if r.url != url]  # a repeat moves to the top
            self.records.insert(0, LinkRecord(url, nick, where, server, stamp))
        del self.records[MAX_LINKS:]

    def nth(self, number: int) -> LinkRecord | None:
        """The link that is number places from the newest, or None after saying why not."""
        if not self.records:
            self.say("No links have been posted yet.")
            return None
        count = len(self.records)
        if not 1 <= number <= count:
            self.say(f"There is only {count} link." if count == 1 else f"There are only {count} links.")
            return None
        return self.records[number - 1]

    def copy(self, number: int = 1) -> None:
        record = self.nth(number)
        if record is not None:
            self.copy_record(record)

    def copy_record(self, record: LinkRecord) -> None:
        if copy_to_clipboard(record.url):
            real = lookalike(record.url)
            careful = f" Careful: it uses lookalike letters. Its real address is {real}." if real else ""
            self.say(f"Copied the link to {domain_of(record.url)}.{careful}")
        else:
            self.say("Could not copy. Another program is using the clipboard.")

    def open(self, number: int = 1) -> None:
        record = self.nth(number)
        if record is not None:
            self.open_record(record)

    def open_record(self, record: LinkRecord) -> None:
        url = record.url
        if not is_openable(url):
            self.say("That is not an ordinary web address, so it was not opened.")
            return
        real = lookalike(url)
        if real is not None and not self.open_lookalike_anyway(url, real):
            self.say("The link was not opened.")
            return
        self.say(f"Opening the link to {domain_of(url)}.")
        try:
            webbrowser.open(url)
        except Exception as error:
            self.say("Could not open it: " + str(error))

    def open_lookalike_anyway(self, url: str, real: str) -> bool:
        """Warn about a site name with lookalike letters. True if you still want it opened."""
        dialog = wx.MessageDialog(
            self.frame,
            f"The address of this link, {domain_of(url)}, uses letters from another alphabet, "
            "which can look just like ordinary letters. A fake site can use this to pass "
            f"for one you know. Its real address is {real}.\n\nOpen it anyway?",
            "Lookalike address",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_WARNING,
        )
        try:
            return dialog.ShowModal() == wx.ID_YES
        finally:
            dialog.Destroy()

    def show(self) -> None:
        """Control+L. A window listing the links, newest first."""
        if not self.records:
            self.say("No links have been posted yet.")
            return
        frame = self.frame
        dialog = LinksDialog(frame, list(self.records), show_server=len(frame.connections) > 1)
        answer = dialog.ShowModal()
        action, chosen = dialog.action, dialog.chosen
        dialog.Destroy()
        frame.input_box.SetFocus()
        if answer == wx.ID_OK and chosen is not None:
            if action == "copy":
                self.copy_record(chosen)
            elif action == "open":
                self.open_record(chosen)

    def command(self, command: str, argument: str) -> None:
        """/links, /copylink [number] and /openlink [number]."""
        if command == "links":
            self.show()
            return
        number = 1
        if argument:
            try:
                number = int(argument.split()[0])
            except ValueError:
                self.say(f"Usage: /{command} with a number, such as /{command} 2 for the second newest.")
                return
        if command == "copylink":
            self.copy(number)
        else:
            self.open(number)
