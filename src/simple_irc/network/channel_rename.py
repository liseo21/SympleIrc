"""Following a channel the server renames (release 3.13).

Some servers can give a channel a new name (IRCv3 channel-rename):

    :server RENAME #old #new :the reason

With "Follow a channel when the server renames it" ticked on the Window tab,
the program asks for this, and everything it knows about the channel moves to
the new name: that you are in it, who is in it, its topic, unread messages,
its window, and your saved choices for it (main_window.py). You hear "#old is
now called #new".

Unticked, the server does what it always did for programs that do not know
about renaming: it makes it look as if you left the old channel and joined the
new one."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CAPS = ("draft/channel-rename", "channel-rename")  # the draft name first, as servers offer it now


def move_key(table: dict[str, Any], old: str, new: str) -> None:
    """Move one entry of a table kept by channel (irc_lower) to the new name."""
    if old in table and old != new:
        table[new] = table.pop(old)


def rename_channel(conn: ServerConnection, old: str, new: str) -> None:
    """Move everything the connection keeps about channel old to channel new."""
    key, new_key = irc_lower(old), irc_lower(new)

    def swap(names: list[str]) -> list[str]:
        return [new if irc_lower(name) == key else name for name in names]

    conn.joined = swap(conn.joined)
    conn.rejoin = swap(conn.rejoin)
    conn.last_joined = swap(conn.last_joined)
    if conn.last_channel and irc_lower(conn.last_channel) == key:
        conn.last_channel = new
    if conn.pending_switch == old.lower():
        conn.pending_switch = new.lower()
    for table in (
        conn.channel_keys,
        conn.latest,
        conn.read_up_to,
        conn.marked_at,
        conn.typing_sent,
        conn.members.channels,
        conn.noise.spoke,
        conn.channel_settings.topics,
    ):
        move_key(table, key, new_key)
    if key in conn.members.loading:
        conn.members.loading = (conn.members.loading - {key}) | {new_key}
    conn.rename_place(old, new)  # unread messages, and where you are typing
