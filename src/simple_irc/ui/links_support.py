"""Collecting the links people post, and bringing them up, copying them and
opening them. Copying is the safe default. Opening a link is always your choice."""

import time
import webbrowser

import wx

from simple_irc.protocol.links import LinkRecord, domain_of, is_openable
from simple_irc.ui.links_dialog import LinksDialog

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


class LinksMixin:
    """The main window's side of links."""

    def add_links(self, urls: list[str], nick: str, where: str, server: str) -> None:
        """Remember links that were just posted. Safe to call from any thread."""
        wx.CallAfter(self.remember_links, urls, nick, where, server)

    def remember_links(self, urls: list[str], nick: str, where: str, server: str) -> None:
        stamp = time.strftime("%H:%M")
        for url in urls:
            self.links = [r for r in self.links if r.url != url]  # a repeat moves to the top
            self.links.insert(0, LinkRecord(url, nick, where, server, stamp))
        del self.links[MAX_LINKS:]

    def nth_link(self, number: int) -> LinkRecord | None:
        """The link that is number places from the newest, or None after saying why not."""
        if not self.links:
            self.add_message("No links have been posted yet.", speak=True)
            return None
        count = len(self.links)
        if not 1 <= number <= count:
            self.add_message(
                f"There is only {count} link." if count == 1 else f"There are only {count} links.",
                speak=True,
            )
            return None
        return self.links[number - 1]

    def copy_link(self, number: int = 1) -> None:
        record = self.nth_link(number)
        if record is None:
            return
        self.copy_record(record)

    def copy_record(self, record: LinkRecord) -> None:
        if copy_to_clipboard(record.url):
            self.add_message(f"Copied the link to {domain_of(record.url)}.", speak=True)
        else:
            self.add_message("Could not copy. Another program is using the clipboard.", speak=True)

    def open_link(self, number: int = 1) -> None:
        record = self.nth_link(number)
        if record is not None:
            self.open_record(record)

    def open_record(self, record: LinkRecord) -> None:
        url = record.url
        if not is_openable(url):
            self.add_message("That is not an ordinary web address, so it was not opened.", speak=True)
            return
        self.add_message(f"Opening the link to {domain_of(url)}.", speak=True)
        try:
            webbrowser.open(url)
        except Exception as error:
            self.add_message("Could not open it: " + str(error), speak=True)

    def show_links(self) -> None:
        """Control+L. A window listing the links, newest first."""
        if not self.links:
            self.add_message("No links have been posted yet.", speak=True)
            return
        show_server = len(self.connections) > 1
        dialog = LinksDialog(self, list(self.links), show_server)
        answer = dialog.ShowModal()
        action, chosen = dialog.action, dialog.chosen
        dialog.Destroy()
        self.input_box.SetFocus()
        if answer == wx.ID_OK and chosen is not None:
            if action == "copy":
                self.copy_record(chosen)
            elif action == "open":
                self.open_record(chosen)

    def link_command(self, command: str, argument: str) -> None:
        """/links, /copylink [number] and /openlink [number]."""
        if command == "links":
            self.show_links()
            return
        number = 1
        if argument:
            try:
                number = int(argument.split()[0])
            except ValueError:
                self.add_message(
                    f"Usage: /{command} with a number, such as /{command} 2 for the second newest.",
                    speak=True,
                )
                return
        if command == "copylink":
            self.copy_link(number)
        else:
            self.open_link(number)
