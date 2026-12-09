"""Registering your nickname (release 2.2): /register, or "Register your
nickname" in the File menu.

A window explains what registering is, then asks for an email address and a
password, typed twice. They are sent to NickServ on the server you are in, as
"REGISTER password email", and are not shown in the messages. The password is
saved with that server, locked as any saved password is (secret.py), so the
program signs you in by itself from the next time it connects. If the server's
login name is blank and you have a different nickname now, the nickname you
registered becomes the login name.

Release 3.15: with "Register nicknames the server's own way" ticked, on a server
that offers IRCv3 account registration, REGISTER is sent to the server instead
(account_registration.py), and its answer is said in plain words."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import wx

from simple_irc.network import account_registration
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MIN_PASSWORD = 6
NOT_CONNECTED = (
    "Connect to the server first: registering is done while you are connected, with the nickname you have."
)
EXPLAINED = (
    "Registering keeps your nickname yours: nobody else can use it while you are away, "
    "and some channels only let in people who are signed in. The network's NickServ "
    "service keeps it for you. Usually it sends a code to your email address to check it, "
    "and says what to do with it."
)


def register_problem(email: str, password: str, again: str) -> tuple[str, str] | None:
    """What is wrong with what was typed, and which box: "email", "password" or
    "again". None if it is fine."""
    name, _at, site = email.partition("@")
    if not name or "." not in site.strip(".") or any(c.isspace() for c in email):
        return "Type your email address, such as name@example.com.", "email"
    if len(password) < MIN_PASSWORD or any(c.isspace() for c in password):
        return (
            f"The password needs at least {MIN_PASSWORD} letters, numbers or signs, and no spaces.",
            "password",
        )
    if password != again:
        return "The two passwords are not the same. Type it again.", "again"
    return None


class RegisterDialog(wx.Dialog):
    """After ShowModal returns OK, email and password hold what was typed."""

    def __init__(self, parent: wx.Window | None, nick: str, network: str) -> None:
        super().__init__(parent, title=f"Register {nick} on {network}")
        self.email = ""
        self.password = ""
        about_label = wx.StaticText(self, label="Ab&out registering")
        self.about = wx.TextCtrl(
            self,
            value=EXPLAINED,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(460, 90),
            name="About registering",
        )
        email_label = wx.StaticText(self, label="&Email address")
        self.email_box = wx.TextCtrl(self, name="Email address")
        password_label = wx.StaticText(
            self, label=f"&Password, at least {MIN_PASSWORD} long (saved locked to your Windows account)"
        )
        self.password_box = wx.TextCtrl(self, style=wx.TE_PASSWORD, name="Password")
        again_label = wx.StaticText(self, label="Type the password &again")
        self.again_box = wx.TextCtrl(self, style=wx.TE_PASSWORD, name="Type the password again")
        self.register_button = wx.Button(self, wx.ID_OK, "&Register")
        cancel_button = wx.Button(self, wx.ID_CANCEL, "Cancel")
        self.register_button.SetDefault()
        self.register_button.Bind(wx.EVT_BUTTON, self.on_register)
        self.boxes = {"email": self.email_box, "password": self.password_box, "again": self.again_box}

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.register_button, 0, wx.RIGHT, 8)
        buttons.Add(cancel_button, 0)
        sizer = wx.BoxSizer(wx.VERTICAL)
        for label, box in (
            (about_label, self.about),
            (email_label, self.email_box),
            (password_label, self.password_box),
            (again_label, self.again_box),
        ):
            sizer.Add(label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
            sizer.Add(box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)
        sizer.Add(buttons, 0, wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.about.SetFocus()  # read first; Tab goes on to the email address

    def on_register(self, event: wx.CommandEvent) -> None:
        email = self.email_box.GetValue().strip()
        password = self.password_box.GetValue()
        problem = register_problem(email, password, self.again_box.GetValue())
        if problem is not None:
            message, box = problem
            wx.MessageBox(message, "Check what you typed", wx.OK | wx.ICON_WARNING, self)
            self.boxes[box].SetFocus()
            return
        self.email, self.password = email, password
        self.EndModal(wx.ID_OK)


def open_register(frame: MainFrame) -> None:
    """/register: register the nickname you have on the server you are in."""
    conn = frame.servers.active
    if conn is None or not conn.connected:
        frame.add_message(NOT_CONNECTED, speak=True)
        return
    dialog = RegisterDialog(frame, conn.nick, conn.name)
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return
        email, password = dialog.email, dialog.password
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    nick = conn.nick
    own_way = account_registration.offered(conn)
    if own_way:
        conn.send_raw(account_registration.register_line(email, password))
    else:
        conn.send_raw(f"PRIVMSG NickServ :REGISTER {password} {email}")
    profile = conn.profile
    account = profile.account
    if not account and irc_lower(nick) != irc_lower(profile.nick):
        account = nick
    saved = frame.set_server_profile(replace(profile, account=account, password=password))
    frame.add_message(
        f"Asked {'the server' if own_way else 'NickServ'} to register {nick}, with {email}. "
        "Its answer comes next. "
        + (
            "Your password is saved, so you are signed in by yourself from the next time you connect."
            if saved
            else "Your password could not be saved: put it in this server's settings to sign in by yourself."
        ),
        speak=True,
    )
