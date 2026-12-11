"""The people list, if you switch it on in settings: who is in the channel you
are in, kept beside the messages and up to date (Alt+P goes to it).

Each person reads as "alice, operator", like the Control+N window. Enter puts
their name in the typing box. Control+Q talks privately with them, and
Control+P starts a private message to them in the typing box, without leaving
where you are. Double-clicking a name talks privately with them too, and so
can Enter, if you choose that in settings (Window tab). The
Applications key (or Shift+F10) gives a menu of what you
can do with them: those, ask who they are (in the messages, or in a window
with Control+I), which client they use, ping
them, or, if you are an operator, change
their rank, kick them, or ban them.
Kicking with a reason asks the reason, and banning asks first. If you
choose in settings (Window tab), the operator choices are only in the menu
in channels where you are an operator.

While you are in the list it stays still, so people joining and leaving do not
move you; it catches up once you leave it, or go to another channel."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.settings.settings_store import place_note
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
        self.shown: list[str] = []  # how they read in the list, with who is away
        self.where: tuple[str, str] | None = None  # (server id, channel) now shown
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, lambda event: self.refresh(), self.timer)
        # What the menu offers: (label, the slash command it runs, with {nick} and
        # {channel} filled in). Like every shortcut, each one is a command you could
        # type (shortcuts.py). /msg is put in the typing box for you to finish, and
        # inserting the name only changes the typing box, so it has no command.
        self.actions: list[tuple[str, str]] = [
            ("&Talk privately\tCtrl+Q", "/query {nick}"),
            ("Send a private &message\tCtrl+P", "/msg {nick} "),
            ("&Who is this?", "/whois {nick}"),
            ("&Show who they are in a window\tCtrl+I", "/info {nick}"),
            ("Their profi&le\tCtrl+F12", "/profile {nick}"),  # release 3.18
            ("Ask which &client they use", "/version {nick}"),
            ("&Ping them", "/ping {nick}"),
            ("Send them a &file", "/dcc send {nick}"),
            ("Chat &directly (DCC)", "/dcc chat {nick}"),
            ("Tell me when they come and &go", "/notify add {nick}"),
            ("&Insert name in the typing box", ""),
            ("Make an &operator (+o)", "/mode {channel} +o {nick}"),
            ("&Remove operator (-o)", "/mode {channel} -o {nick}"),
            ("Give &voice (+v)", "/mode {channel} +v {nick}"),
            ("Take voice &away (-v)", "/mode {channel} -v {nick}"),
            ("&Kick from the channel", "/kick {nick}"),
            # Release 2.8: these two ask first.
            ("Kick with a reaso&n...", "/kick {nick} {reason}"),
            ("&Ban from the channel...", "/ban {nick}"),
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

    def note_for(self, conn: ServerConnection | None, nick: str) -> str:
        """ ", note: met at the meetup" after a name, if you chose that (release 6.6)."""
        if conn is None or not self.frame.settings.people_notes:
            return ""
        note = place_note(self.frame.settings.person_notes, conn.profile.id, nick)
        return f", note: {note}" if note else ""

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
        # "away" after someone who is, when the server says (IRCv3 away-notify).
        members = found[0].members if found else None
        # "bot" after a bot, if you chose that (release 3.19).
        bots = frame.settings.mark_bots
        shown = [
            spoken_name(name, marks)
            + (", away" if members and members.is_away(name.lstrip(marks)) else "")
            + (", bot" if bots and members and members.is_bot(name.lstrip(marks)) else "")
            + self.note_for(found[0] if found else None, name.lstrip(marks))
            for name in names
        ]
        if names != self.names or shown != self.shown:
            chosen = self.chosen()
            self.names = names
            self.shown = shown
            listbox.Set(shown)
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

    def focused_choice(self) -> tuple[ServerConnection, str] | None:
        """The server and the name you are on, if you are in the people list (for Control+I)."""
        if not self.enabled or wx.Window.FindFocus() is not self.frame.people_list:
            return None
        found, nick = self.place(), self.chosen()
        return (found[0], nick) if found is not None and nick else None

    # ---- doing something with someone ------------------------------------------------

    def insert(self, nick: str) -> None:
        box = self.frame.input_box
        text = box.GetValue()
        box.SetValue(f"{nick}: " if not text else f"{text.rstrip()} {nick} ")
        box.SetInsertionPointEnd()
        box.SetFocus()

    def message(self, nick: str) -> None:
        """Start a private message to nick in the typing box: Enter sends it, and
        you stay where you are. What was already typed becomes the message."""
        box = self.frame.input_box
        text = box.GetValue().strip()
        box.SetValue(f"/msg {nick} {text}")
        box.SetInsertionPointEnd()
        box.SetFocus()

    def act(self, command: str) -> None:
        """Run one of the menu's commands for the person you are on."""
        found, nick = self.place(), self.chosen()
        if found is None or nick is None:
            self.frame.add_message("Choose someone in the people list first.", speak=True)
            return
        conn, channel = found
        if not command:
            self.insert(nick)
        elif command.startswith("/msg "):
            self.message(nick)
        elif "{reason}" in command:
            reason = self.ask_reason(nick, channel)
            if reason is not None:
                run = command.format(nick=nick, channel=channel, reason=reason).rstrip()
                self.frame.commands.handle(run, connection=conn)
        elif command.startswith("/ban ") and not self.sure_to_ban(nick, channel):
            return
        else:
            self.frame.commands.handle(command.format(nick=nick, channel=channel), connection=conn)

    def ask_reason(self, nick: str, channel: str) -> str | None:
        """Kick with a reason: asks it. None if you changed your mind."""
        dialog = wx.TextEntryDialog(
            self.frame, f"Why are you kicking {nick} from {channel}? They and the channel see this.", "Kick"
        )
        try:
            return " ".join(dialog.GetValue().split()) if dialog.ShowModal() == wx.ID_OK else None
        finally:
            dialog.Destroy()

    def sure_to_ban(self, nick: str, channel: str) -> bool:
        answer = wx.MessageBox(
            f"Ban {nick} from {channel}? They cannot join again until the ban is removed "
            "(Control+R, the channel settings).",
            "Ban",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
            self.frame,
        )
        return answer == wx.YES

    def is_operator_choice(self, command: str) -> bool:
        return command.startswith(("/mode ", "/kick ", "/ban "))

    def on_double_click(self, event: wx.CommandEvent) -> None:
        """Double-clicking a name talks privately with them, as Control+Q does."""
        self.act(self.actions[0][1])

    def on_key(self, event: wx.KeyEvent) -> None:
        """Enter puts the name in the typing box, or talks privately with them if you
        chose that in settings. Control+Q talks privately with them, and Control+P
        starts a private message to them."""
        code = event.GetKeyCode()
        if code in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            if self.frame.settings.people_enter_query:
                self.act(self.actions[0][1])
            elif nick := self.chosen():
                self.insert(nick)
            return
        plain_control = event.ControlDown() and not (event.AltDown() or event.ShiftDown())
        if plain_control and code in (ord("Q"), ord("P")):
            self.act(self.actions[0 if code == ord("Q") else 1][1])
            return
        event.Skip()

    def menu(self) -> wx.Menu:
        menu = wx.Menu()
        found = self.place()
        hide_operator = (
            self.frame.settings.op_menu_when_op
            and found is not None
            and not found[0].members.is_operator(found[1], found[0].nick)
        )
        for item_id, (label, command) in zip(self.action_ids, self.actions, strict=True):
            if hide_operator and self.is_operator_choice(command):
                continue  # you are not an operator here (release 2.8)
            if command.startswith("/profile") and not self.frame.settings.profiles:
                continue  # profiles are off (release 3.18)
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
