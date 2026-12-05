"""The window that lists who is in a channel (Control+N)."""

from __future__ import annotations

import wx

WORDS = {"~": "owner", "&": "admin", "@": "operator", "%": "half operator", "+": "voice"}


def spoken_name(name: str, marks: str) -> str:
    """How a name reads in a list: "alice, operator" rather than "@alice"."""
    if name[:1] and name[:1] in marks and name[:1] in WORDS:
        return f"{name[1:]}, {WORDS[name[0]]}"
    return name


class NamesDialog(wx.Dialog):
    """Pick a person, then talk to them privately, ask who they are, or put
    their name in the typing box. After ShowModal returns OK, action is
    "query", "message", "whois" or "insert", and chosen is the name, without its mark."""

    def __init__(self, parent: wx.Window, channel: str, names: list[str], marks: str) -> None:
        count = f"{len(names)} {'person' if len(names) == 1 else 'people'}"
        super().__init__(parent, title=f"People in {channel}, {count}")
        self.names = names
        self.marks = marks
        self.action = None
        self.chosen = None

        # Each name comes first, so typing a letter jumps to it, and its mark is
        # said as a word after it: "alice, operator" rather than "at alice".
        label = wx.StaticText(self, label=f"&People in {channel}, operators first")
        self.name_list = wx.ListBox(self, name="People", size=(360, 260))
        self.name_list.Set([self.spoken(name) for name in names])
        if names:
            self.name_list.SetSelection(0)
        self.query_button = wx.Button(self, label="&Talk privately")
        self.insert_button = wx.Button(self, label="&Insert name in the typing box")
        self.message_button = wx.Button(self, label="Send a private &message")
        self.whois_button = wx.Button(self, label="&Who is this?")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.insert_button.SetDefault()  # Enter puts the name in the typing box
        self.query_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("query"))
        self.insert_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("insert"))
        self.message_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("message"))
        self.whois_button.Bind(wx.EVT_BUTTON, lambda event: self.choose("whois"))
        self.name_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.choose("insert"))

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        for button in (self.insert_button, self.query_button, self.message_button, self.whois_button):
            buttons.Add(button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.name_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.name_list.SetFocus()

    def spoken(self, name: str) -> str:
        """How a name reads in the list: "alice, operator" rather than "@alice"."""
        return spoken_name(name, self.marks)

    def choose(self, action: str) -> None:
        index = self.name_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        self.action = action
        self.chosen = self.names[index].lstrip(self.marks)
        self.EndModal(wx.ID_OK)
