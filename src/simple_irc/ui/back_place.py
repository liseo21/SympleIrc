"""Back to where you were (/back, release 3.79).

/back    Alt+Shift+B: go back to the channel or conversation you were in
         just before this one. Again, and you are back where you started,
         so it switches between two places."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame) -> None:
    """/back."""
    say = frame.review.speak_now
    catchup = frame.catchup
    catchup.check()  # notice a move made since the window was last idle
    before = catchup.before
    if before is None:
        say("There is nowhere to go back to yet.")
        return
    server, place = before
    conn = next((c for c in frame.connections if c.profile.id == server), None)
    name = conn.find_place(place) if conn is not None else None
    if conn is None or not name:
        say("The place you were in before is not open any more.")
        return
    if conn is not frame.servers.active:
        frame.servers.active = conn
    conn.switch_to(name)
    frame.buffers.follow()
    catchup.check()
    say("Back in " + frame.places.where(conn, name) + ".")
