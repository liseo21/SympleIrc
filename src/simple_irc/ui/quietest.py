"""The quietest channels (/quietest, release 3.98): the opposite of /busiest.

/quietest     your channels on every server, quietest first (up to 5), each
              with how long since anyone spoke there; a channel no one has
              spoken in since the program started comes first"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

QUIETEST_NAMED = 5
SILENT = "no messages since the program started"


def quietest(frame: MainFrame) -> None:
    """/quietest."""
    say = frame.review.speak_now
    now = time.time()
    several = len(frame.connections) > 1
    found: list[tuple[float, str]] = []
    for conn in frame.connections:
        for name in conn.joined:
            shown = f"{name} on {conn.name}" if several else name
            recent = conn.spoken.get(irc_lower(name))
            last = recent[-1][0] if recent else None
            found.append((float("inf") if last is None else now - last, shown))
    if not found:
        say("You are not in any channels.")
        return
    found.sort(key=lambda item: -item[0])
    named = "; ".join(
        f"{name}, {SILENT}" if quiet == float("inf") else f"{name}, {how_long(max(1, quiet))}"
        for quiet, name in found[:QUIETEST_NAMED]
    )
    say(f"Quietest first: {named}.")
