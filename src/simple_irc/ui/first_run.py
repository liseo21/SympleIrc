"""The first time the program runs (no settings saved yet), it asks for your
nickname before anything connects. Every server still using the default
nickname gets the one you choose, and stops joining the test channel the
program was built in (##apple-test), so you start in no channel. Cancel, or
leave it blank, and you are Guest followed by four digits, which you can
change later in settings or with /nick.

Then (release 2.2) it offers the list of networks (settings/networks.py),
with Libera.Chat chosen, and a channel to start in: the network's own, such
as #libera, or none. Cancel the list and it is Libera.Chat, in no channel,
as before."""

from __future__ import annotations

import random
from dataclasses import replace

import wx

from simple_irc.protocol.irc_protocol import nick_problem
from simple_irc.settings.networks import Network
from simple_irc.settings.settings_store import ServerProfile, Settings, read_settings, save_settings
from simple_irc.ui import network_choice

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


def with_network(settings: Settings, network: Network, channels: str) -> Settings:
    """settings with the first server changed to network, joining channels.
    Its nickname, id and the rest stay as they are."""
    if not settings.servers:
        return settings
    first = settings.servers[0]
    chosen = replace(first, name=network.name, server=network.address, port=network.port, channels=channels)
    return replace(settings, servers=(chosen, *settings.servers[1:]))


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
    """Asks for your nickname, then a network and a channel, and saves them.
    Returns the nickname."""
    settings, _problem = read_settings()
    nick = ask_nickname()
    settings = with_nick(settings, nick)
    network = network_choice.choose_network(None)
    if network is not None:
        settings = with_network(settings, network, network_choice.ask_channel(None, network))
    save_settings(settings)
    return nick
