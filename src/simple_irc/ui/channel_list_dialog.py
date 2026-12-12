"""The channel list window (release 1.4): F11, or /list.

It asks the server for its channels and shows them busiest first, each read as
"#python, 1,204 people: The Python language". The search box comes first:
type words and the list keeps only channels with all of them in the name or
topic. Enter in the search box, or Down, goes to the list. In the list, Enter
(or Alt+J) joins the channel you are on and closes the window. Alt+R gets the
list again from the server. /list python opens it already searched.

A big network sends tens of thousands of channels, which take a few seconds to
arrive; the list's label says how many so far, and the window keeps working
while they come."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from simple_irc.network.channel_list import ChannelList, ListedChannel, search

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MOST_SHOWN = 1000  # filling a list box with more is slow (5,000 takes half a second); searching narrows it
SEARCH_DELAY_MS = 300  # wait this long after typing stops before searching
CHECK_MS = 1000  # how often to look for more of the list while it arrives


class ChannelListDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the channel to join."""

    def __init__(
        self,
        parent: wx.Window | None,
        listing: ChannelList,
        server: str,
        text: str,
        say: Callable[[str], None],
    ) -> None:
        super().__init__(parent, title=f"Channels on {server}")
        self.listing = listing
        self.server = server
        self.say = say
        self.chosen: str | None = None
        self.found: list[ListedChannel] = []
        self.seen = -1  # how many channels had arrived when the list was last shown
        self.was_fetching = listing.fetching
        self.closing = False

        search_label = wx.StaticText(self, label="&Search by name or topic")
        self.search_box = wx.TextCtrl(
            self, value=text, style=wx.TE_PROCESS_ENTER, name="Search by name or topic"
        )
        self.list_label = wx.StaticText(self, label="&Channels")
        self.channel_list = wx.ListBox(self, name="Channels", size=(640, 300))
        self.join_button = wx.Button(self, label="&Join")
        self.refresh_button = wx.Button(self, label="&Refresh from the server")
        self.close_button = wx.Button(self, wx.ID_CANCEL, "C&lose")
        self.join_button.SetDefault()  # Enter in the list joins

        self.search_box.Bind(wx.EVT_TEXT, self.on_text)
        self.search_box.Bind(wx.EVT_TEXT_ENTER, lambda event: self.to_list())
        self.search_box.Bind(wx.EVT_KEY_DOWN, self.on_search_key)
        self.channel_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.join())
        self.join_button.Bind(wx.EVT_BUTTON, lambda event: self.join())
        self.refresh_button.Bind(wx.EVT_BUTTON, lambda event: self.refresh_from_server())
        # Both timers belong to the window and are stopped before it goes (release 9.4:
        # a search timer going off after Escape closed the window crashed the program).
        self.search_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda event: self.when_alive(self.show_found), self.search_timer)
        self.check_timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda event: self.when_alive(self.check), self.check_timer)
        self.Bind(wx.EVT_WINDOW_DESTROY, self.on_destroy)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        for button in (self.join_button, self.refresh_button):
            buttons.Add(button, 0, wx.RIGHT, 8)
        buttons.Add(self.close_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(search_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.search_box, 0, wx.EXPAND | wx.ALL, 10)
        sizer.Add(self.list_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.channel_list, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)

        self.show_found()
        self.check_timer.Start(CHECK_MS)
        self.search_box.SetFocus()
        self.search_box.SetInsertionPointEnd()

    def stop_timers(self) -> None:
        """Stop looking for more of the list and searching: the window is going."""
        self.closing = True
        for timer in (self.check_timer, self.search_timer):
            if timer.IsRunning():
                timer.Stop()

    def when_alive(self, then: Callable[[], None]) -> None:
        """Run then, unless the window is closing or gone."""
        if not self.closing and self and self.channel_list:
            then()

    def on_close(self, event: wx.CloseEvent) -> None:
        self.stop_timers()
        event.Skip()

    def EndModal(self, retCode: int) -> None:  # noqa: N802 (wx's own name)
        self.stop_timers()  # Escape, Close, or joining
        super().EndModal(retCode)

    def on_destroy(self, event: wx.WindowDestroyEvent) -> None:
        if event.GetEventObject() is self:
            self.stop_timers()
        event.Skip()

    # ---- showing what matches ------------------------------------------------------

    def label_text(self) -> str:
        listing = self.listing
        total = len(listing.channels)
        if listing.fetching:
            got = f"getting the list from the server, {total:,} so far"
        elif total == 0:
            got = "none" if listing.complete else "not received. Refresh asks again"
            if listing.fakes:
                got += ", only fake channels so far: refresh in a minute or two"
        else:
            got = f"{total:,} on the server" + (", more than could be kept" if listing.cut_short else "")
        if self.search_box.GetValue().strip() and total:
            got += f", {len(self.found):,} match"
        if len(self.found) > MOST_SHOWN:
            got += f", the busiest {MOST_SHOWN:,} shown: search to narrow it"
        return f"&Channels: {got}"

    def show_found(self) -> None:
        """Search again, and show the result. The channel you were on stays chosen."""
        before = self.selected()
        self.seen = len(self.listing.channels)
        self.found = search(self.listing.channels, self.search_box.GetValue())
        shown = self.found[:MOST_SHOWN]
        self.channel_list.Set([channel.describe() for channel in shown])
        names = [channel.name for channel in shown]
        if before in names:
            self.channel_list.SetSelection(names.index(before))
        elif shown:
            self.channel_list.SetSelection(0)
        self.list_label.SetLabel(self.label_text())

    def selected(self) -> str | None:
        index = self.channel_list.GetSelection()
        shown = self.found[:MOST_SHOWN]
        return shown[index].name if index != wx.NOT_FOUND and index < len(shown) else None

    def check(self) -> None:
        """While the list arrives: show more of it, but not under you while you read
        the list. Say when it has all arrived."""
        listing = self.listing
        reading = wx.Window.FindFocus() is self.channel_list
        if len(listing.channels) != self.seen and not reading:
            self.show_found()
        else:
            self.list_label.SetLabel(self.label_text())
        if self.was_fetching and not listing.fetching:
            if reading:
                self.show_found()
            note = listing.fake_note()  # release 9.0
            self.say(
                f"Channel list: {len(listing.channels):,} channels on {self.server}."
                + (f" {note}" if note else "")
            )
        self.was_fetching = listing.fetching

    # ---- what you do ----------------------------------------------------------------

    def on_text(self, event: wx.CommandEvent) -> None:
        if not self.closing:
            self.search_timer.StartOnce(SEARCH_DELAY_MS)

    def on_search_key(self, event: wx.KeyEvent) -> None:
        if event.GetKeyCode() == wx.WXK_DOWN:
            self.to_list()
        else:
            event.Skip()

    def to_list(self) -> None:
        if self.search_timer.IsRunning():
            self.search_timer.Stop()
            self.show_found()
        self.channel_list.SetFocus()

    def join(self) -> None:
        name = self.selected()
        if name is None:
            return
        self.chosen = name
        self.EndModal(wx.ID_OK)

    def refresh_from_server(self) -> None:
        if self.listing.request(fresh=True):
            self.was_fetching = True
            self.show_found()
            self.say("Getting the channel list again.")
        else:
            self.say("The channel list is still arriving.")
        self.search_box.SetFocus()


def open_list(frame: MainFrame, text: str) -> None:
    """F11, or /list [words]: the channel list window, for the server you are on."""
    conn = frame.servers.active
    if conn is None or not conn.registered:
        frame.add_message("Not connected, so there is no channel list to get.", speak=True)
        return
    conn.channel_list.request()
    dialog = ChannelListDialog(
        frame, conn.channel_list, conn.name, text.strip(), lambda said: frame.add_message(said, speak=True)
    )
    try:
        if dialog.ShowModal() != wx.ID_OK or dialog.chosen is None:
            return
        chosen = dialog.chosen
    finally:
        dialog.stop_timers()
        dialog.Destroy()
        frame.input_box.SetFocus()
    conn.handle_command("join", chosen)
