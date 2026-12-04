"""The window that lists the links people have posted."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.protocol.links import LinkRecord


def describe(record: LinkRecord, show_server: bool) -> str:
    """How one link reads in the list: who, where and when come first, then the address."""
    where = f"{record.nick} in {record.where}, {record.time}"
    if show_server:
        where = f"{record.server}, {where}"
    return f"{where}: {record.url}"


class LinksDialog(wx.Dialog):
    """Pick a link, then copy it or open it. After ShowModal returns OK,
    action is "copy" or "open" and chosen is the link you picked."""

    def __init__(self, parent: wx.Window, links: list[LinkRecord], show_server: bool) -> None:
        super().__init__(parent, title="Links")
        self.links = links
        self.action = None
        self.chosen = None

        label = wx.StaticText(self, label="&Links, newest first")
        self.link_list = wx.ListBox(self, name="Links", size=(640, 220))
        self.link_list.Set([describe(r, show_server) for r in links])
        if links:
            self.link_list.SetSelection(0)
        self.copy_button = wx.Button(self, label="&Copy link")
        self.open_button = wx.Button(self, label="&Open in browser")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.copy_button.SetDefault()  # so pressing Enter copies, which is the safe choice
        self.copy_button.Bind(wx.EVT_BUTTON, self.on_copy)
        self.open_button.Bind(wx.EVT_BUTTON, self.on_open)
        self.link_list.Bind(wx.EVT_LISTBOX_DCLICK, self.on_copy)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.copy_button, 0, wx.RIGHT, 8)
        buttons.Add(self.open_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.link_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.link_list.SetFocus()

    def choose(self, action: str) -> None:
        index = self.link_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        self.action = action
        self.chosen = self.links[index]
        self.EndModal(wx.ID_OK)

    def on_copy(self, event: wx.CommandEvent) -> None:
        self.choose("copy")

    def on_open(self, event: wx.CommandEvent) -> None:
        self.choose("open")
