"""The flood guard: pacing the lines sent to a server.

Servers cut off anyone who sends too many lines too fast. A big paste, or a
script that goes wrong, could do that. So a few lines go straight away, and
after that one line goes every couple of seconds, the way other IRC programs
pace them. Lines are never dropped while connected, only held back, and they
always go in the order they were given.

This file only does the counting. server_connection.py holds the lines back."""

import time
from collections import deque
from collections.abc import Callable

BURST = 5  # lines that may go straight away, after a quiet spell
GAP = 2.0  # seconds between lines once those are used up
TELL_AT = 5  # say "sending slowly" when this many lines are waiting
# Most lines that may wait, about three minutes' worth. More than that is a
# script gone wrong, and sending it all would take hours: the rest are not sent.
MAX_WAITING = 100


class SendPacer:
    """A token bucket: it holds up to burst tokens, one comes back every gap
    seconds, and each line sent uses one."""

    def __init__(
        self, burst: int = BURST, gap: float = GAP, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.burst = burst
        self.gap = gap
        self.clock = clock
        self.tokens = float(burst)
        self.last = clock()
        self.waiting: deque[str] = deque()  # lines held back, oldest first
        self.told = False  # "sending slowly" has been said for this batch
        self.overflowed = False  # "too many lines" has been said for this batch

    def refill(self) -> None:
        now = self.clock()
        self.tokens = min(float(self.burst), self.tokens + (now - self.last) / self.gap)
        self.last = now

    def take(self) -> bool:
        """Use a token if there is one. True means a line may be sent now."""
        self.refill()
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False

    def wait_time(self) -> float:
        """Seconds until the next token."""
        self.refill()
        return max(0.0, (1 - self.tokens) * self.gap)


def is_urgent(line: str) -> bool:
    """Lines that must never wait behind others: answering the server's
    "are you there?", asking it the same, and saying goodbye. If these waited
    behind a long paste, a healthy connection could be taken for a dead one."""
    command = line.split(" ", 1)[0].upper()
    return command in ("PING", "PONG", "QUIT")
