"""The first time the program runs (no settings saved yet), it asks for your
nickname before anything connects. Every server still using the default
nickname gets the one you choose, and stops joining the test channel the
program was built in (##apple-test), so you start in no channel. Cancel, or
leave it blank, and you are Guest followed by four digits, which you can
change later in settings or with /nick."""

from __future__ import annotations

import random
from dataclasses import replace

import wx

from simple_irc.protocol.irc_protocol import nick_problem
from simple_irc.settings.settings_store import ServerProfile, Settings, read_settings, save_settings

DEFAULT_NICK = ServerProfile().nick
TEST_CHANNEL = ServerProfile().channels
QUESTION = (
    "Welcome to Simple IRC Client.\n\n"
    "Choose a nickname: the name people see you as in chat. "
    "You can change it later in settings, or by typing /nick."
)


def guest_nick() -> str:
    return f"Guest{random.randint(1000, 9999)}"


def with_nick(settings: Settings, nick: str) -> Settings:
    """settings with nick on every server that still has the default nickname,
    and no longer joining the test channel."""
    servers = tuple(
        replace(s, nick=nick, channels="" if s.channels == TEST_CHANNEL else s.channels)
        if s.nick == DEFAULT_NICK
        else s
        for s in settings.servers
    )
    return replace(settings, servers=servers)


def ask_nickname(parent: wx.Window | None = None) -> str:
    """Asks until a usable nickname is given. Cancel or blank gives a guest name."""
    value = ""
    question = QUESTION
    while True:
        dialog = wx.TextEntryDialog(parent, question, "Your nickname", value)
        try:
            if dialog.ShowModal() != wx.ID_OK:
                return guest_nick()
            value = dialog.GetValue().strip()
        finally:
            dialog.Destroy()
        if not value:
            return guest_nick()
        problem = nick_problem(value)
        if not problem:
            return value
        question = problem + "\n\n" + QUESTION


def welcome() -> str:
    """Asks for your nickname and saves it. Returns the nickname."""
    settings, _problem = read_settings()
    nick = ask_nickname()
    save_settings(with_nick(settings, nick))
    return nick
