"""The conversation window (release 3.10, Control+F2 or /thread): a message, and
every reply to it and to its replies that the program remembers, oldest first,
so a run of replies can be read in order. Enter, or Reply (Alt+R), replies to
the message you are on; Escape closes it."""

from __future__ import annotations

import wx

from simple_irc.network.message_refs import MessageRef


def thread_lines(refs: list[MessageRef]) -> list[str]:
    """How each message reads in the list: "bob: hello", "You, replying to bob: hi".
    Whom a message replies to is said when it is not the one just before it."""
    by_id = {ref.msgid: ref for ref in refs}
    lines = []
    for index, ref in enumerate(refs):
        who = "You" if ref.own else ref.nick
        note = ""
        answered = by_id.get(ref.reply_to)
        if answered is not None and (index == 0 or refs[index - 1].msgid != ref.reply_to):
            note = ", replying to you" if answered.own else f", replying to {answered.nick}"
        lines.append(f"{who}{note}: {ref.text}")
    return lines


class ThreadDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the message to reply to."""

    def __init__(self, parent: wx.Window, refs: list[MessageRef], current: MessageRef) -> None:
        count = f"{len(refs)} {'message' if len(refs) == 1 else 'messages'}"
        super().__init__(parent, title=f"Conversation in {current.place}, {count}")
        self.refs = refs
        self.chosen: MessageRef | None = None

        label = wx.StaticText(self, label="&Messages in this conversation, oldest first")
        self.message_list = wx.ListBox(self, name="Messages in this conversation", size=(520, 300))
        self.message_list.Set(thread_lines(refs))
        at = next((i for i, ref in enumerate(refs) if ref.msgid == current.msgid), len(refs) - 1)
        if refs:
            self.message_list.SetSelection(at)
        self.reply_button = wx.Button(self, label="&Reply to this message")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.reply_button.SetDefault()  # Enter replies to the message you are on
        self.reply_button.Bind(wx.EVT_BUTTON, lambda event: self.reply())
        self.message_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.reply())

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.reply_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.message_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.message_list.SetFocus()

    def reply(self) -> None:
        index = self.message_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        self.chosen = self.refs[index]
        self.EndModal(wx.ID_OK)
