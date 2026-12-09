"""The who-is window (release 2.4): Control+I, or /info name.

Control+I on a name in the people list asks the server who they are; anywhere
else it asks whose name, in a small box, leaving the typing box alone. When the
answer comes, a small window lists it, one fact a line: nickname, real name,
the account they are signed in with, the channels you share, how long they
have been idle, whether they are away and why, whether their connection is
secure. Buttons: Talk privately, Ask their client (CTCP version), Add as a
friend, Ignore. Escape closes it.

/whois and Control+Shift+W still answer in the messages, unless you choose
the window for them too in settings (Window tab)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.network.whois_info import WhoisInfo
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

# The buttons: (label, the command each runs once the window has closed).
BUTTONS = (
    ("&Talk privately", "/query {nick}"),
    ("Ask their &client", "/version {nick}"),
    ("Add as a &friend", "/notify add {nick}"),
    ("&Ignore", "/ignore {nick}"),
)


class WhoisDialog(wx.Dialog):
    """After ShowModal returns OK, chosen is the command to run."""

    def __init__(self, parent: wx.Window | None, info: WhoisInfo, my_channels: list[str]) -> None:
        super().__init__(parent, title=f"Who is {info.nick}")
        self.info = info
        self.chosen = ""
        label = wx.StaticText(self, label=f"&About {info.nick}")
        self.facts = wx.ListBox(
            self, choices=info.lines(my_channels), name=f"About {info.nick}", size=(460, 200)
        )
        self.facts.SetSelection(0)
        self.buttons: list[wx.Button] = []
        row = wx.BoxSizer(wx.HORIZONTAL)
        for text, command in BUTTONS:
            button = wx.Button(self, label=text)
            button.Bind(wx.EVT_BUTTON, lambda event, run=command: self.choose(run))
            row.Add(button, 0, wx.RIGHT, 8)
            self.buttons.append(button)
        close = wx.Button(self, wx.ID_CANCEL, "Cl&ose")
        row.Add(close, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.facts, 1, wx.EXPAND | wx.ALL, 10)
        sizer.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        self.SetSizerAndFit(sizer)
        self.facts.SetFocus()

    def choose(self, command: str) -> None:
        self.chosen = command.format(nick=self.info.nick)
        self.EndModal(wx.ID_OK)


def ask(frame: MainFrame, conn: ServerConnection, nick: str) -> None:
    """Ask the server who nick is, for the window."""
    conn.whois_window.add(irc_lower(nick))
    conn.send_raw("WHOIS " + nick)


def ask_name(frame: MainFrame) -> str:
    """Asks whose name, for Control+I away from the people list. "" if cancelled."""
    dialog = wx.TextEntryDialog(frame, "Type their nickname.", "Who is someone")
    try:
        answer = dialog.GetValue() if dialog.ShowModal() == wx.ID_OK else ""
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    return answer.split()[0] if answer.split() else ""


def command(frame: MainFrame, argument: str, connection: ServerConnection | None = None) -> None:
    """/info name opens the window for them. /info alone (Control+I) uses the name
    chosen in the people list if you are there, or asks whose name."""
    nick = argument.split()[0] if argument.split() else ""
    conn = connection or frame.servers.active
    if not nick:
        found = frame.people.focused_choice()
        if found is not None:
            conn, nick = found
    if not nick:
        nick = ask_name(frame)
        if not nick:
            return
    if conn is None or not conn.connected:
        frame.add_message("Not connected right now.", speak=True)
        return
    ask(frame, conn, nick)


def profile_command(frame: MainFrame, argument: str, connection: ServerConnection | None = None) -> None:
    """/profile name says someone's profile (release 3.18, profiles.py). /profile alone
    (Control+F12) uses the name chosen in the people list, the person you are talking
    to privately, or asks whose name."""
    nick = argument.split()[0] if argument.split() else ""
    conn = connection or frame.servers.active
    if not nick:
        found = frame.people.focused_choice()
        if found is not None:
            conn, nick = found
        elif conn is not None and conn.channel and conn.channel[:1] not in ("#", "&"):
            nick = conn.channel
    if conn is None or not conn.connected:
        frame.add_message("Not connected right now.", speak=True)
        return
    problem = conn.profiles.problem()
    if problem:
        frame.add_message(problem, speak=True)
        return
    if not nick:
        nick = ask_name(frame)
        if not nick:
            return
    conn.profiles.ask(nick)


def show(frame: MainFrame, conn: ServerConnection, info: WhoisInfo) -> None:
    """Open the window for an answer that has come, then do what was chosen."""
    if conn not in frame.connections:
        return
    dialog = WhoisDialog(frame, info, list(conn.joined))
    try:
        if dialog.ShowModal() != wx.ID_OK or not dialog.chosen:
            return
        chosen = dialog.chosen
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    frame.commands.handle(chosen, connection=conn)
