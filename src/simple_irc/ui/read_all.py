"""Marking everything read (/readall, release 3.78).

/readall    Alt+Shift+R: clears the unread counts in every channel and
            conversation, on every server, at once, and tells servers that
            keep read markers, as going to each one would."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame) -> None:
    """/readall."""
    count = 0
    for conn in frame.connections:
        for key, (_, _, place) in list(conn.unread.items()):
            conn.unread.pop(key, None)
            conn.unread_lines.pop(key, None)
            conn.mark_read(place, now=True)
            count += 1
    for buffer in frame.buffers.others.values():  # the counts in the list of windows too
        buffer.new = buffer.mentions = 0
    frame.buffers.refresh_list()
    if not count:
        frame.review.speak_now("Nothing is unread.")
        return
    frame.review.speak_now(f"Marked {count} place{'' if count == 1 else 's'} read.")
