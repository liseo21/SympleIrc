"""The actions window (release 2.1): Control+K, or /actions.

A search box first, then every action the program can do (actions.py), each
read as "Make the sound pack louder, Control+F8 (/soundvolume up)". Typing in
the search box narrows the list to actions with every word typed. Down goes to
the list. Enter, in the search box or the list, does the action that is chosen
(the first match, until you choose another), and the window closes; Alt+D does
it too. An action that needs more, such as joining a channel, is put in the
typing box for you to finish, the way its key does.

/actions and some words opens it already searched."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.ui.actions import Action, all_actions, search

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


class ActionsDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the action to do."""

    def __init__(self, parent: wx.Window | None, actions: list[Action], text: str = "") -> None:
        super().__init__(parent, title="Find an action")
        self.actions = actions
        self.found: list[Action] = []
        self.chosen: Action | None = None

        search_label = wx.StaticText(self, label="&Search for an action")
        self.search_box = wx.TextCtrl(
            self, value=text, style=wx.TE_PROCESS_ENTER, name="Search for an action"
        )
        self.list_label = wx.StaticText(self, label="&Actions")
        self.action_list = wx.ListBox(self, name="Actions", size=(560, 300))
        self.do_button = wx.Button(self, label="&Do it")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.do_button.SetDefault()  # Enter in the list does it

        self.search_box.Bind(wx.EVT_TEXT, lambda event: self.show_found())
        self.search_box.Bind(wx.EVT_TEXT_ENTER, lambda event: self.do())
        self.search_box.Bind(wx.EVT_KEY_DOWN, self.on_search_key)
        self.action_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.do())
        self.do_button.Bind(wx.EVT_BUTTON, lambda event: self.do())

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.do_button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(search_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.search_box, 0, wx.EXPAND | wx.ALL, 10)
        sizer.Add(self.list_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.action_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)

        self.show_found()
        self.search_box.SetFocus()
        self.search_box.SetInsertionPointEnd()

    def show_found(self) -> None:
        """Search again, and show the result, with the first match chosen."""
        self.found = search(self.actions, self.search_box.GetValue())
        self.action_list.Set([action.describe() for action in self.found])
        if self.found:
            self.action_list.SetSelection(0)
        count = len(self.found)
        if not self.search_box.GetValue().strip():
            label = f"&Actions: all {count}"
        elif count == 0:
            label = "&Actions: none match"
        else:
            label = f"&Actions: {count} match" + ("es" if count != 1 else "")
        self.list_label.SetLabel(label)
        self.do_button.Enable(bool(self.found))

    def on_search_key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() == wx.WXK_DOWN and self.found:
            self.action_list.SetFocus()
        else:
            event.Skip()

    def do(self) -> None:
        index = self.action_list.GetSelection()
        if index == wx.NOT_FOUND or index >= len(self.found):
            return
        self.chosen = self.found[index]
        self.EndModal(wx.ID_OK)


def open_actions(frame: MainFrame, text: str = "") -> None:
    """Control+K, or /actions [words]: find an action, and do it once the window has closed."""
    settings = frame.settings
    actions = all_actions(settings.key_bindings, settings.repeat_shortcuts, settings.buffers)
    dialog = ActionsDialog(frame, actions, text.strip())
    try:
        if dialog.ShowModal() != wx.ID_OK or dialog.chosen is None:
            return
        chosen = dialog.chosen
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    frame.shortcuts.run(chosen.command)
