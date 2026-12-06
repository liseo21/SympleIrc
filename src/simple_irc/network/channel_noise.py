"""Busy channels made calm (release 2.6): Control+E, or /channelnoise.

For each channel you choose how many of the joins, leaves and nickname changes
are shown:
  all     every one, as before (the default);
  recent  only people who talked there in the last 10 minutes;
  none    none of them.
A hidden line is still in the review buffer (Control+Up and Down), but is not
shown in the messages or spoken.

In a channel not on "all", a netsplit (two servers losing touch, and everyone
on the far side leaving at once, with the two servers' names as the reason)
becomes one line, "Netsplit: 43 people left", and their coming back another."""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

from simple_irc.network.event_loop import network
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

RECENT_SECONDS = 10 * 60  # "talked recently"
SPLIT_WAIT = 3.0  # seconds without another split line before the count is said
SPLIT_RETURN = 30 * 60  # people coming back this soon after a split count as its end
SERVER_NAME = re.compile(r"^[A-Za-z0-9*][A-Za-z0-9.*-]*\.[A-Za-z0-9.*-]+$")


def is_netsplit(reason: str) -> bool:
    """A quit reason like "irc.one.net irc.two.net": two different server names."""
    words = reason.split()
    return len(words) == 2 and words[0] != words[1] and all(SERVER_NAME.match(word) for word in words)


def people(count: int) -> str:
    return f"{count} {'person' if count == 1 else 'people'}"


class ChannelNoise:
    def __init__(self, conn: ServerConnection, clock: Callable[[], float] = time.monotonic) -> None:
        self.conn = conn
        self.clock = clock
        self.spoke: dict[str, dict[str, float]] = {}  # channel: person: when they last talked there
        self.split_gone: dict[str, float] = {}  # person: when they left in a netsplit
        self.returned: dict[str, float] = {}  # person: when they came back from one
        self.split_servers = ""
        self.left = 0  # people gone in the split now being counted
        self.back = 0  # people back from one
        self.flush_waiting: asyncio.TimerHandle | None = None

    def mode(self, channel: str) -> str:
        """What you chose with /channelnoise for channel: "all", "recent" or "none"."""
        key = (self.conn.profile.id, irc_lower(channel))
        for server, where, mode in self.conn.frame.settings.channel_noise:
            if (server, where) == key:
                return mode
        return "all"

    def talked(self, channel: str, nick: str) -> None:
        self.spoke.setdefault(irc_lower(channel), {})[irc_lower(nick)] = self.clock()

    def renamed(self, old: str, new: str) -> None:
        for people_here in self.spoke.values():
            when = people_here.pop(irc_lower(old), None)
            if when is not None:
                people_here[irc_lower(new)] = when

    def talked_recently(self, channel: str, nick: str) -> bool:
        when = self.spoke.get(irc_lower(channel), {}).get(irc_lower(nick))
        return when is not None and self.clock() - when < RECENT_SECONDS

    def hides(self, channel: str, nick: str) -> bool:
        """Whether a join, leave or nickname change by nick in channel is hidden."""
        mode = self.mode(channel)
        return mode == "none" or (mode == "recent" and not self.talked_recently(channel, nick))

    def hides_everywhere(self, channels: Iterable[str], nick: str) -> bool:
        """For a quit or nickname change, which has no one channel: hidden only if
        every channel of yours they were in hides it."""
        channels = list(channels)
        return bool(channels) and all(self.hides(channel, nick) for channel in channels)

    # ---- netsplits ---------------------------------------------------------------

    def split_quit(self, nick: str, reason: str, channels: list[str]) -> bool:
        """nick quit. True if it was part of a netsplit, to be counted, not shown."""
        if not is_netsplit(reason) or not channels or any(self.mode(c) == "all" for c in channels):
            return False
        self.split_gone[irc_lower(nick)] = self.clock()
        self.split_servers = reason
        self.left += 1
        self.flush_soon()
        return True

    def split_join(self, nick: str, channel: str) -> bool:
        """nick joined channel. True if they are coming back from a netsplit: counted, not shown."""
        if self.mode(channel) == "all":
            return False
        who, now = irc_lower(nick), self.clock()
        gone = self.split_gone.pop(who, None)
        if gone is not None and now - gone < SPLIT_RETURN:
            self.returned[who] = now
            self.back += 1
            self.flush_soon()
            return True
        back = self.returned.get(who)
        return back is not None and now - back < SPLIT_WAIT * 10  # their other channels

    def flush_soon(self) -> None:
        """Say the counts once the split lines stop coming."""
        if not network.in_loop():
            return  # the tests call flush themselves
        if self.flush_waiting is not None:
            self.flush_waiting.cancel()
        self.flush_waiting = asyncio.get_running_loop().call_later(SPLIT_WAIT, self.flush)

    def flush(self) -> None:
        self.flush_waiting = None
        if self.left:
            first, _, second = self.split_servers.partition(" ")
            self.conn.add_message(
                f"Netsplit: {people(self.left)} left, as {first} and {second} lost touch.", speak=True
            )
            self.left = 0
        if self.back:
            self.conn.add_message(f"Netsplit over: {people(self.back)} came back.", speak=True)
            self.back = 0
