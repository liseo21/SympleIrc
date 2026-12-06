"""Choosing a network from the list (release 2.2): on the first start, and
"Add from the list of networks" on the Servers tab."""

from __future__ import annotations

import wx

from simple_irc.protocol.irc_protocol import parse_channels
from simple_irc.settings.networks import NETWORKS, Network

QUESTION = (
    "Choose a network. Each is a separate place, with its own people and channels; "
    "you can add others later in settings."
)
CHANNEL_QUESTION = (
    "Choose a channel to start in. {channel} is {title}'s own channel, for help and news. "
    "Leave it blank to start in none: /join, or F11 for the channel list, finds others later."
)


def choose_network(parent: wx.Window | None, question: str = QUESTION) -> Network | None:
    """Asks which network, with Libera.Chat chosen to start with. None if cancelled."""
    dialog = wx.SingleChoiceDialog(
        parent, question, "Choose a network", [network.describe() for network in NETWORKS]
    )
    try:
        dialog.SetSelection(0)
        if dialog.ShowModal() != wx.ID_OK:
            return None
        index = dialog.GetSelection()
    finally:
        dialog.Destroy()
    return NETWORKS[index] if 0 <= index < len(NETWORKS) else None


def ask_channel(parent: wx.Window | None, network: Network) -> str:
    """Asks which channel to start in, offering the network's own. "" for none."""
    question = CHANNEL_QUESTION.format(channel=network.channel, title=network.title)
    dialog = wx.TextEntryDialog(parent, question, "A channel to start in", network.channel)
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return ""
        return ", ".join(parse_channels(dialog.GetValue()))
    finally:
        dialog.Destroy()
