"""The people list, if you switch it on in settings: who is in the channel you
are in, kept beside the messages and up to date (Alt+P goes to it).

Each person reads as "alice, operator", like the Control+N window. Enter puts
their name in the typing box. The Applications key (or Shift+F10) gives a menu
of what you can do with them: talk privately, ask who they are, or, if you are
an operator, change their rank or kick them.

While you are in the list it stays still, so people joining and leaving do not
move you; it catches up once you leave it, or go to another channel."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

from simple_irc.ui.buffers_support import ALL
from simple_irc.ui.names_dialog import spoken_name

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

REFRESH_MS = 1000  # how often the list checks for people joining and leaving


class PeopleList:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.names: list[str] = []  # as the server gave them, with marks, as now shown
        self.where: tuple[str, str] | None = None  # (server id, channel) now shown
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, lambda event: self.refresh(), self.timer)
        # What the menu offers: (label, what it does with a nickname).
        self.actions: list[tuple[str, Callable[[ServerConnection, str, str], object]]] = [
            ("&Talk privately", lambda conn, channel, nick: conn.handle_command("query", nick)),
            ("&Who is this?", lambda conn, channel, nick: conn.handle_command("whois", nick)),
            ("&Insert name in the typing box", lambda conn, channel, nick: self.insert(nick)),
            (
                "Make an &operator (+o)",
                lambda conn, channel, nick: conn.handle_command("mode", f"{channel} +o {nick}"),
            ),
            (
                "&Remove operator (-o)",
                lambda conn, channel, nick: conn.handle_command("mode", f"{channel} -o {nick}"),
            ),
            (
                "Give &voice (+v)",
                lambda conn, channel, nick: conn.handle_command("mode", f"{channel} +v {nick}"),
            ),
            (
                "Take voice &away (-v)",
                lambda conn, channel, nick: conn.handle_command("mode", f"{channel} -v {nick}"),
            ),
            ("&Kick from the channel", lambda conn, channel, nick: conn.handle_command("kick", nick)),
        ]
        self.action_ids = [wx.NewIdRef() for _ in self.actions]
        for item_id, (_, action) in zip(self.action_ids, self.actions, strict=True):
            frame.Bind(wx.EVT_MENU, lambda event, run=action: self.act(run), id=item_id)

    @property
    def enabled(self) -> bool:
        return self.frame.settings.people_list

    def place(self) -> tuple[ServerConnection, str] | None:
        """The server and channel whose people are shown: the window you are in, if
        separate windows are on, otherwise the channel you are typing to."""
        frame = self.frame
        buffers = frame.buffers
        if buffers.enabled and buffers.shown != ALL:
            conn = buffers.connection(buffers.shown[0])
            channel = buffers.buffer(buffers.shown).place
        else:
            conn = frame.servers.active
            channel = conn.channel if conn else None
        if conn is None or not channel or channel[:1] not in ("#", "&"):
            return None
        return conn, channel

    def apply_setting(self) -> None:
        """The list was switched on or off in settings."""
        self.frame.show_people_list(self.enabled)
        if self.enabled:
            self.timer.Start(REFRESH_MS)
            self.refresh(force=True)
        else:
            self.timer.Stop()

    def stop(self) -> None:
        self.timer.Stop()

    def moved(self) -> None:
        """Called for each new line: if you are somewhere else now, show its people at once."""
        if self.enabled:
            found = self.place()
            where = (found[0].profile.id, found[1].lower()) if found else None
            if where != self.where:
                self.refresh(force=True)

    def refresh(self, force: bool = False) -> None:
        if not self.enabled:
            return
        frame = self.frame
        listbox = frame.people_list
        if not force and wx.Window.FindFocus() is listbox:
            return  # stay still while you read it
        found = self.place()
        if found is None:
            names, label, marks = [], "&People: not in a channel", ""
            self.where = None
        else:
            conn, channel = found
            names, marks = conn.members.names(channel), conn.members.marks
            count = f"{len(names)} {'person' if len(names) == 1 else 'people'}"
            label = f"&People in {channel}, {count}" if names else f"&People in {channel}: not known yet"
            self.where = (conn.profile.id, channel.lower())
        if frame.people_label.GetLabel() != label:
            frame.people_label.SetLabel(label)
        if names != self.names:
            chosen = self.chosen()
            self.names = names
            listbox.Set([spoken_name(name, marks) for name in names])
            plain = [name.lstrip(marks) for name in names]
            if chosen in plain:
                listbox.SetSelection(plain.index(chosen))

    def chosen(self) -> str | None:
        """The nickname you are on in the list, without its mark."""
        index = self.frame.people_list.GetSelection()
        if index == wx.NOT_FOUND or index >= len(self.names):
            return None
        found = self.place()
        marks = found[0].members.marks if found else ""
        return self.names[index].lstrip(marks)

    # ---- doing something with someone ------------------------------------------------

    def insert(self, nick: str) -> None:
        box = self.frame.input_box
        text = box.GetValue()
        box.SetValue(f"{nick}: " if not text else f"{text.rstrip()} {nick} ")
        box.SetInsertionPointEnd()
        box.SetFocus()

    def act(self, action: Callable[[ServerConnection, str, str], object]) -> None:
        found, nick = self.place(), self.chosen()
        if found is None or nick is None:
            self.frame.add_message("Choose someone in the people list first.", speak=True)
            return
        conn, channel = found
        action(conn, channel, nick)

    def on_key(self, event: wx.KeyEvent) -> None:
        """Enter puts the name in the typing box."""
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            nick = self.chosen()
            if nick:
                self.insert(nick)
            return
        event.Skip()

    def menu(self) -> wx.Menu:
        menu = wx.Menu()
        for item_id, (label, _) in zip(self.action_ids, self.actions, strict=True):
            menu.Append(item_id, label)
            if label.startswith("&Insert"):
                menu.AppendSeparator()
        return menu

    def on_menu(self, event: wx.ContextMenuEvent) -> None:
        """The Applications key, Shift+F10 or a right click: what you can do with them."""
        if self.chosen() is None:
            return
        menu = self.menu()
        self.frame.PopupMenu(menu)
        menu.Destroy()
