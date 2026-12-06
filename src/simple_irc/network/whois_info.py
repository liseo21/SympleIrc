"""Who someone is (release 2.4): a /whois reply gathered into one record, and
read as lines for the who-is window (ui/whois_window.py), one fact a line.

The server sends a reply as several numbered lines (311, 312, 317, 319, 330,
671, 301 and so on), ended by 318. irc_events.py fills in a WhoisInfo as they
come, and at the end either says it in the messages as before, or opens the
window: for Control+I and /info, or for every /whois if you chose that in
settings."""

from __future__ import annotations

from dataclasses import dataclass, field

from simple_irc.protocol.irc_protocol import irc_lower


def how_long(seconds: int) -> str:
    """Seconds in words, roughly: "40 seconds", "5 minutes", "3 hours"."""
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if seconds >= size:
            count = seconds // size
            return f"{count} {unit}{'' if count == 1 else 's'}"
    return f"{seconds} second{'' if seconds == 1 else 's'}"


@dataclass
class WhoisInfo:
    nick: str
    address: str = ""  # user@host
    real_name: str = ""
    server: str = ""
    operator: bool = False  # a server operator
    idle: int | None = None  # seconds
    channels: list[str] = field(default_factory=list)  # without their rank marks
    account: str = ""
    away: str | None = None  # the away message, or None if not away
    secure: bool = False

    def lines(self, my_channels: list[str]) -> list[str]:
        """What the window lists. my_channels are the ones you are in, for "Channels you share"."""
        lines = [f"Nickname: {self.nick}"]
        if self.real_name:
            lines.append(f"Real name: {self.real_name}")
        lines.append(
            f"Signed in as: {self.account}" if self.account else "Signed in: not that the server says"
        )
        mine = {irc_lower(c) for c in my_channels}
        shared = [c for c in self.channels if irc_lower(c) in mine]
        others = [c for c in self.channels if irc_lower(c) not in mine]
        lines.append("Channels you share: " + (", ".join(shared) if shared else "none"))
        if others:
            lines.append("Also in: " + ", ".join(others))
        if self.idle is not None:
            lines.append(f"Idle: {how_long(self.idle)}")
        lines.append(f"Away: {self.away}" if self.away is not None else "Away: no")
        lines.append(
            "Secure connection: yes" if self.secure else "Secure connection: not that the server says"
        )
        if self.operator:
            lines.append("A server operator")
        if self.address:
            lines.append(f"Address: {self.address}")
        if self.server:
            lines.append(f"Server: {self.server}")
        return lines
