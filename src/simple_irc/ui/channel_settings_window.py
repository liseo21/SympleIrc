"""The channel settings window (release 2.8): Control+R, or /channelsettings.

For the channel you are in: the topic, in a box you can change if you are
allowed to; the modes as tick boxes (invite only, moderated, no messages from
outside, only operators change the topic, secret), a key and a limit on how
many people; and the bans, the exceptions to them and the invite list, each
with a Remove button. If you are not an operator there, it shows them without
letting you change them.

Nothing changes until you press OK. Then each change is sent as /mode or
/topic would send it (network/channel_settings.py), and the server's answer
is said like any other mode change."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.network.channel_settings import FLAG_MODES, LIST_LETTERS, ChannelState, mode_lines

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

MAX_LIMIT = 100000
# Each list's label and Remove button, with Alt keys that do not clash.
LIST_LABELS = {
    "b": ("&Bans", "&Remove ban"),
    "e": ("&Exceptions to the bans", "Remove e&xception"),
    "I": ("Invite &list", "Remove invite entr&y"),
}


class ChannelSettingsDialog(wx.Dialog):
    def __init__(self, parent: wx.Window | None, state: ChannelState) -> None:
        # The title says whether you can change them, as NVDA reads it first.
        can = state.can_change
        where = f"Settings for {state.channel}"
        super().__init__(parent, title=where if can else f"{where}: only shown, as you are not an operator")
        self.before = state
        self.after = state.copy()
        page = self
        sizer = wx.BoxSizer(wx.VERTICAL)

        topic_label = wx.StaticText(
            page, label="&Topic" if state.can_change_topic() else "&Topic (only shown)"
        )
        self.topic_box = wx.TextCtrl(page, value=state.topic, name="Topic", size=(520, -1))
        self.topic_box.SetEditable(state.can_change_topic())
        sizer.Add(topic_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.topic_box, 0, wx.EXPAND | wx.ALL, 10)

        self.flag_boxes: dict[str, wx.CheckBox] = {}
        for letter, label in FLAG_MODES:
            box = wx.CheckBox(page, label=f"{label} (+{letter})")
            box.SetValue(letter in state.flags)
            box.Enable(can)
            self.flag_boxes[letter] = box
            sizer.Add(box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.key_check = wx.CheckBox(page, label="Needs a &key (a password) to join (+k)")
        self.key_check.SetValue(bool(state.key))
        self.key_check.Enable(can)
        key_label = wx.StaticText(page, label="&What the key is")
        self.key_box = wx.TextCtrl(page, value=state.key, name="What the key is")
        self.key_check.Bind(wx.EVT_CHECKBOX, lambda event: self.update_enabled())
        sizer.Add(self.key_check, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(key_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        sizer.Add(self.key_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.limit_check = wx.CheckBox(page, label="A limit on &how many people can be in it (+l)")
        self.limit_check.SetValue(bool(state.limit))
        self.limit_check.Enable(can)
        limit_label = wx.StaticText(page, label="&Up to how many people")
        self.limit_box = wx.SpinCtrl(
            page, min=1, max=MAX_LIMIT, initial=state.limit or 50, name="Up to how many people"
        )
        self.limit_check.Bind(wx.EVT_CHECKBOX, lambda event: self.update_enabled())
        sizer.Add(self.limit_check, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(limit_label, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        sizer.Add(self.limit_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.lists: dict[str, wx.ListBox] = {}
        self.remove_buttons: dict[str, wx.Button] = {}
        for letter in LIST_LETTERS:
            if letter not in state.lists:
                continue  # this server has no such list
            title, remove_label = LIST_LABELS[letter]
            entries = state.lists[letter]
            name = title.replace("&", "")
            if entries is None:
                shown = [f"Not shown: the server shows the {name.lower()} only to operators"]
            else:
                shown = list(entries) or ["None"]
            label = wx.StaticText(page, label=f"{title} ({len(entries or [])})")
            listbox = wx.ListBox(page, choices=shown, name=name, size=(520, 70))
            listbox.SetSelection(0)
            button = wx.Button(page, label=remove_label)
            button.Bind(wx.EVT_BUTTON, lambda event, which=letter: self.remove(which))
            self.lists[letter] = listbox
            self.remove_buttons[letter] = button
            sizer.Add(label, 0, wx.LEFT | wx.RIGHT, 10)
            sizer.Add(listbox, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
            sizer.Add(button, 0, wx.ALL, 10)

        buttons = self.CreateSeparatedButtonSizer(wx.OK | wx.CANCEL)
        sizer.Add(buttons, 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.update_enabled()
        self.topic_box.SetFocus()

    def update_enabled(self) -> None:
        can = self.before.can_change
        self.key_box.Enable(can and self.key_check.GetValue())
        self.limit_box.Enable(can and self.limit_check.GetValue())
        for letter, button in self.remove_buttons.items():
            button.Enable(can and bool(self.after.lists.get(letter)))

    def remove(self, letter: str) -> None:
        entries = self.after.lists.get(letter)
        listbox = self.lists[letter]
        index = listbox.GetSelection()
        if not entries or index == wx.NOT_FOUND or index >= len(entries):
            return
        entries.pop(index)
        listbox.Delete(index)
        if not entries:
            listbox.Append("None")
        listbox.SetSelection(min(index, listbox.GetCount() - 1))
        listbox.SetFocus()  # back on the list, which NVDA reads
        self.update_enabled()

    def wanted(self) -> ChannelState:
        """What you have chosen, to compare with how it was."""
        after = self.after
        after.topic = self.topic_box.GetValue().strip()
        after.flags = {letter for letter, box in self.flag_boxes.items() if box.GetValue()}
        after.key = self.key_box.GetValue().strip() if self.key_check.GetValue() else ""
        if self.key_check.GetValue() and not after.key:
            after.key = self.before.key
        after.limit = self.limit_box.GetValue() if self.limit_check.GetValue() else 0
        return after


def command(frame: MainFrame, argument: str, connection: ServerConnection | None = None) -> None:
    """/channelsettings [#channel], or Control+R: ask the server, then open the window."""
    conn = connection or frame.servers.active
    if conn is None or not conn.connected:
        frame.add_message("Not connected right now.", speak=True)
        return
    word = argument.split()[0] if argument.split() else ""
    channel = word or conn.channel or ""
    if channel[:1] not in ("#", "&"):
        frame.add_message("Go to a channel first, or type /channelsettings and the channel.", speak=True)
        return
    conn.channel_settings.ask(channel)
    frame.add_message(f"Asking the server for the settings of {channel}.")


def show(frame: MainFrame, conn: ServerConnection, state: ChannelState) -> None:
    """Open the window, now the settings are in, and send what you changed."""
    if conn not in frame.connections:
        return
    dialog = ChannelSettingsDialog(frame, state)
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return
        lines = mode_lines(state, dialog.wanted())
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    if not lines:
        frame.add_message(f"Nothing was changed in {state.channel}.", speak=True)
        return
    for line in lines:
        conn.send_raw(line)
