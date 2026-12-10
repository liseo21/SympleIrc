"""The time now (/clock, Alt+Shift+T, release 3.84), leaving and joining a
channel again (/rejoin, release 3.85), and who runs a channel (/ops,
release 3.86).

  /clock     the time and date, such as "3:42 PM, Thursday 10 December"
  /rejoin    leave the channel you are in and join it again straight away
  /ops       the operators in the channel you are in, and which are away"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
MAX_OPS_NAMED = 15


def clock_text(now: time.struct_time) -> str:
    """ "3:42 PM, Thursday 10 December", the same whatever the Windows language."""
    hour = now.tm_hour % 12 or 12
    half = "AM" if now.tm_hour < 12 else "PM"
    return f"{hour}:{now.tm_min:02d} {half}, {DAYS[now.tm_wday]} {now.tm_mday} {MONTHS[now.tm_mon - 1]}"


def clock(frame: MainFrame) -> None:
    """/clock."""
    frame.review.speak_now(clock_text(time.localtime()) + ".")


def rejoin(frame: MainFrame) -> None:
    """/rejoin."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    if not conn.connected:
        say(f"You are not connected to {conn.name}.")
        return
    channel = conn.channel
    conn.send_raw(f"PART {channel} :Rejoining")
    conn.pending_switch = channel.lower()  # back to typing there once joined
    conn.send_raw(conn.join_line(channel))  # with its password, if it has one
    say(f"Rejoining {channel}.")


def ops(frame: MainFrame) -> None:
    """/ops."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    place = conn.channel
    members = conn.members
    found = []
    for marked in members.names(place):
        name = marked.lstrip(members.marks)
        if members.is_operator(place, name):
            found.append(name + (" (away)" if members.is_away(irc_lower(name)) else ""))
    if not found:
        say(f"No one in {place} is an operator, as far as the server has said.")
        return
    shown = found[:MAX_OPS_NAMED]
    more = f", and {len(found) - MAX_OPS_NAMED} more" if len(found) > MAX_OPS_NAMED else ""
    who = "1 operator" if len(found) == 1 else f"{len(found)} operators"
    say(f"{who} in {place}: {', '.join(shown)}{more}.")
