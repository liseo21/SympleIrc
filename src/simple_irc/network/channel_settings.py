"""A channel's settings, for the channel settings window (release 2.8):
Control+R, or /channelsettings.

The topic is kept as the server sends it (on joining, and each change). The
rest is asked for when the window is wanted: the modes (MODE #channel, answered
by 324), then each list the server has, the bans (367, ended by 368), the
exceptions to them (348, 349) and the invite list (346, 347). A server may
refuse a list to someone who is not an operator (482), and then the window
says so. Once every answer is in, the window opens.

Nothing changes until you press OK. Then each change is sent as the line
/mode or /topic would send (mode_lines), and the server's answer is said as
any mode change is."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from simple_irc.network.channel_members import chanmode_groups
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

# The modes shown as tick boxes, with what each means.
FLAG_MODES = (
    ("i", "&Invite only"),
    ("m", "&Moderated: only people with voice or above can talk"),
    ("n", "&No messages from outside the channel"),
    ("t", "Only operators change the to&pic"),
    ("s", "&Secret: not in the channel list"),
)
# The lists: letter -> (an entry's number, the end's number, what the list is).
LISTS = {
    "b": ("367", "368", "bans"),
    "e": ("348", "349", "exceptions to the bans"),
    "I": ("346", "347", "invite list"),
}
LIST_LETTERS = "beI"
MAX_ENTRIES = 500  # the most kept of each list


@dataclass
class ChannelState:
    """What the window shows, and, once changed, what you want."""

    channel: str
    topic: str = ""
    flags: set[str] = field(default_factory=set)  # of FLAG_MODES
    key: str = ""
    limit: int = 0  # 0: no limit
    # letter -> entries, or None if the server would not show that list
    lists: dict[str, list[str] | None] = field(default_factory=dict)
    can_change: bool = False  # you are an operator there

    def copy(self) -> ChannelState:
        return copy.deepcopy(self)

    def can_change_topic(self) -> bool:
        return self.can_change or "t" not in self.flags


def read_modes(state: ChannelState, modes: str, parameters: list[str], takes_value: str = "kl") -> None:
    """A 324 answer, such as "+ntkl" "secret" "20", into state. takes_value is
    every letter that comes with a value here, from the server's CHANMODES, so
    one such as f or j does not take the key's or the limit's."""
    remaining = list(parameters)
    flag_letters = {letter for letter, _ in FLAG_MODES}
    state.flags = set()
    for letter in modes.lstrip("+"):
        if letter in flag_letters:
            state.flags.add(letter)
        elif letter == "k":
            # Some servers hide the key from people outside the channel.
            state.key = remaining.pop(0) if remaining else "*"
        elif letter == "l":
            value = remaining.pop(0) if remaining else ""
            state.limit = int(value) if value.isdigit() else 0
        elif letter in takes_value and remaining:
            remaining.pop(0)  # a mode this window does not show, and its value


def mode_lines(before: ChannelState, after: ChannelState) -> list[str]:
    """The lines to send to change the channel from before to after."""
    channel = before.channel
    lines = []
    if after.topic.strip() != before.topic.strip() and before.can_change_topic():
        lines.append(f"TOPIC {channel} :{after.topic}")
    adding = "".join(letter for letter, _ in FLAG_MODES if letter in after.flags - before.flags)
    removing = "".join(letter for letter, _ in FLAG_MODES if letter in before.flags - after.flags)
    if adding or removing:
        lines.append(
            f"MODE {channel} " + (f"+{adding}" if adding else "") + (f"-{removing}" if removing else "")
        )
    if after.key != before.key:
        if before.key:
            lines.append(f"MODE {channel} -k {before.key}")
        if after.key:
            lines.append(f"MODE {channel} +k {after.key}")
    if after.limit != before.limit:
        lines.append(f"MODE {channel} +l {after.limit}" if after.limit else f"MODE {channel} -l")
    for letter in LIST_LETTERS:
        kept = after.lists.get(letter) or []
        for entry in before.lists.get(letter) or []:
            if entry not in kept:
                lines.append(f"MODE {channel} -{letter} {entry}")
    return lines


class ChannelSettings:
    """Gathers one channel's settings at a time, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.topics: dict[str, str] = {}  # channel (irc_lower) -> its topic
        self.list_modes = LIST_LETTERS  # the lists this server has (its 005 CHANMODES)
        self.takes_value = "kl"  # the modes that come with a value in a 324 answer
        self.state: ChannelState | None = None  # being gathered
        self.waiting: list[str] = []  # the lists still to come, in the order asked
        self.got_modes = False

    # ---- what the server says anyway ----------------------------------------------

    def topic(self, channel: str, text: str) -> None:
        self.topics[irc_lower(channel)] = text

    def server_features(self, token: str) -> None:
        """CHANMODES=eIbq,k,flj,CFLMPQScgimnprstz: the first group are the lists."""
        lists = token.partition("=")[2].split(",")[0]
        self.list_modes = "".join(letter for letter in LIST_LETTERS if letter in lists)
        groups = chanmode_groups(token)
        if groups is not None:
            self.takes_value = "".join(groups)

    # ---- gathering, for the window --------------------------------------------------

    def ask(self, channel: str) -> None:
        conn = self.conn
        self.state = ChannelState(
            channel,
            topic=self.topics.get(irc_lower(channel), ""),
            can_change=conn.members.is_operator(channel, conn.nick),
        )
        self.waiting = list(self.list_modes)
        self.got_modes = False
        conn.send_raw(f"MODE {channel}")
        for letter in self.waiting:
            conn.send_raw(f"MODE {channel} +{letter}")

    def gathering(self, channel: str) -> bool:
        return self.state is not None and irc_lower(self.state.channel) == irc_lower(channel)

    def modes(self, channel: str, parameters: list[str]) -> bool:
        """324. True if it was for the window, so is not shown."""
        if not self.gathering(channel) or self.got_modes or self.state is None:
            return False
        read_modes(self.state, parameters[0] if parameters else "", parameters[1:], self.takes_value)
        self.got_modes = True
        self.finish_if_done()
        return True

    def entry(self, letter: str, channel: str, mask: str) -> bool:
        if not self.gathering(channel) or letter not in self.waiting or self.state is None:
            return False
        entries = self.state.lists.setdefault(letter, [])
        if entries is not None and len(entries) < MAX_ENTRIES:
            entries.append(mask)
        return True

    def list_end(self, letter: str, channel: str) -> bool:
        if not self.gathering(channel) or letter not in self.waiting or self.state is None:
            return False
        self.waiting.remove(letter)
        self.state.lists.setdefault(letter, [])
        self.finish_if_done()
        return True

    def refused(self, channel: str | None) -> bool:
        """482 (not an operator), or 472 (no such mode): the next list will not come."""
        if self.state is None or not self.waiting:
            return False
        if channel is not None and not self.gathering(channel):
            return False
        self.state.lists[self.waiting.pop(0)] = None
        self.finish_if_done()
        return True

    def finish_if_done(self) -> None:
        state = self.state
        if state is None or not self.got_modes or self.waiting:
            return
        self.state = None
        self.conn.frame.show_channel_settings(self.conn, state)

    def stop(self) -> None:
        """The connection ended."""
        self.state = None
        self.waiting = []
