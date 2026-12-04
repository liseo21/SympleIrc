"""The window that lists the links people have posted."""

import wx


def describe(record, show_server):
    """How one link reads in the list: who, where and when come first, then the address."""
    where = "%s in %s, %s" % (record["nick"], record["where"], record["time"])
    if show_server:
        where = record["server"] + ", " + where
    return "%s: %s" % (where, record["url"])


class LinksDialog(wx.Dialog):
    """Pick a link, then copy it or open it. After ShowModal returns OK,
    action is "copy" or "open" and chosen is the link you picked."""

    def __init__(self, parent, links, show_server):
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
        self.copy_button.SetDefault()   # so pressing Enter copies, which is the safe choice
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

    def choose(self, action):
        index = self.link_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        self.action = action
        self.chosen = self.links[index]
        self.EndModal(wx.ID_OK)

    def on_copy(self, event):
        self.choose("copy")

    def on_open(self, event):
        self.choose("open")
