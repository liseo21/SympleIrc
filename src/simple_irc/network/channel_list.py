"""The server's list of channels (release 1.4), for the channel list window
(F11, /list).

The server sends it as one reply per channel (322), between a start (321) and
an end (323). On a big network that is tens of thousands of lines, so it is
collected here as it arrives, on the network thread, and the window shows how
far it has got. A list fetched in the last few minutes is used again, unless
you ask for it fresh."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import strip_codes

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

MAX_CHANNELS = 100_000  # the most kept, however many the server has
MAX_TOPIC = 300  # characters of each topic kept
MAX_NAME = 100
REUSE_FOR = 600  # seconds a list is used again before it is fetched fresh
GIVE_UP = 60  # seconds without a word from the server before asking again is allowed
MODES = re.compile(r"^\[\+[^\]]*\]\s*")  # some servers start each topic with the channel's modes
# Some servers list made-up channels to a new connection, to confuse spam bots, and the
# real list only after you have been connected a while (release 9.0): these are left out.
FAKE = re.compile(r"\bfake channel\b", re.IGNORECASE)


@dataclass(frozen=True)
class ListedChannel:
    name: str
    users: int
    topic: str

    def describe(self) -> str:
        """How it reads in the window: "#python, 1,204 people: The Python language"."""
        people = "1 person" if self.users == 1 else f"{self.users:,} people"
        return f"{self.name}, {people}" + (f": {self.topic}" if self.topic else "")

    def matches(self, words: list[str]) -> bool:
        """Whether every word searched for is in its name or topic."""
        text = f"{self.name} {self.topic}".lower()
        return all(word in text for word in words)


def search(channels: list[ListedChannel], text: str) -> list[ListedChannel]:
    """The channels whose name or topic has every word in text, busiest first."""
    words = text.lower().split()
    found = [c for c in channels if c.matches(words)] if words else list(channels)
    found.sort(key=lambda c: (-c.users, c.name.lower()))
    return found


class ChannelList:
    """One server's list of channels, as it arrives."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.channels: list[ListedChannel] = []
        self.fetching = False
        self.complete = False
        self.fetched_at = 0.0
        self.cut_short = False  # more than MAX_CHANNELS arrived
        self.heard_at = 0.0  # when the server last sent part of the list
        self.fakes = 0  # made-up channels left out (release 9.0)

    def fresh_enough(self) -> bool:
        return self.complete and time.time() - self.fetched_at < REUSE_FOR

    def request(self, fresh: bool = False) -> bool:
        """Ask the server for its list, unless one is on its way or recent enough.
        Returns True if it was asked for. Safe to call from the window."""
        stuck = self.fetching and time.time() - self.heard_at > GIVE_UP
        if (self.fetching and not stuck) or (self.fresh_enough() and not fresh):
            return False
        self.channels = []
        self.complete = self.cut_short = False
        self.fakes = 0
        self.fetching = True
        self.heard_at = time.time()
        self.conn.send_raw("LIST")
        return True

    def on_start(self) -> None:
        """321: the list starts."""
        self.channels = []
        self.fakes = 0
        self.fetching = True
        self.complete = self.cut_short = False

    def on_item(self, params: list[str]) -> None:
        """322: one channel: you, the channel, how many are in it, its topic."""
        self.heard_at = time.time()
        if len(params) < 3 or params[1][:1] not in ("#", "&"):
            return
        if len(self.channels) >= MAX_CHANNELS:
            self.cut_short = True
            return
        users = int(params[2]) if params[2].isdigit() else 0
        topic = " ".join(strip_codes(params[3] if len(params) > 3 else "").split())
        topic = MODES.sub("", topic)[:MAX_TOPIC]
        if FAKE.search(topic):
            self.fakes += 1
            return
        self.channels.append(ListedChannel(params[1][:MAX_NAME], users, topic))

    def on_end(self) -> None:
        """323: the end of the list."""
        self.fetching = False
        self.complete = True
        # Only made-up channels: the next /list asks again, rather than using this one.
        self.fetched_at = 0.0 if self.fakes and not self.channels else time.time()

    def fake_note(self) -> str:
        """What to say about made-up channels left out, or nothing."""
        if not self.fakes:
            return ""
        many = "1 fake channel" if self.fakes == 1 else f"{self.fakes:,} fake channels"
        return (
            f"{many} left out. This server shows new connections fake channels to stop spam bots, "
            "and the real list after you have been connected a while. "
            "Press Refresh from the server in a minute or two."
        )

    def stopped(self) -> None:
        """The connection ended part way, or the server refused: what arrived is kept
        to look through, and the next /list asks again."""
        self.fetching = False
