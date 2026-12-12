"""Starting where you left off (release 8.5): with "When the program starts, go back to the
channel I was in when I closed it" ticked on the Window tab, closing the program keeps the
server and channel you were in, and the next start makes that server the one in front and,
once it connects, joins that channel if it needs to and goes to it."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def remember(frame: MainFrame) -> None:
    """Closing: keep where you are, if you chose that. Only channels are kept."""
    if not frame.settings.start_where_left:
        return
    conn = frame.servers.active
    channel = conn.channel if conn is not None and conn.channel else ""
    place = (
        (conn.profile.id, channel)
        if conn is not None and conn.profile.id and channel[:1] in ("#", "&")
        else ()
    )
    if place != frame.settings.last_place:
        frame.change_settings(last_place=place)


def choose(frame: MainFrame) -> None:
    """Starting: put the server you left off on in front, and have it go to the channel."""
    if not frame.settings.start_where_left or len(frame.settings.last_place) != 2:
        return
    server, channel = frame.settings.last_place
    for conn in frame.servers.connections:
        if conn.profile.id == server:
            frame.servers.active = conn
            conn.start_place = channel
            return
