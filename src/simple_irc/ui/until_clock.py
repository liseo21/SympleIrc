"""How long until a time (/until, release 4.5).

/until 17:00     how long until 5:00 PM: today, or tomorrow if it has passed;
                 also /until 5pm, /until 5:30 pm or /until 9
/until           how long until midnight"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from simple_irc.ui.reminders import how_long, parse_clock, seconds_until

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /until and a time, such as /until 17:00, /until 5pm or /until 5:30 pm; /until alone is midnight."
)


def clock_words(hour: int, minute: int) -> str:
    """ "5:00 PM", "12:30 AM"."""
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def until_text(hour: int, minute: int, now: datetime) -> str:
    """ "2 hours and 15 minutes until 5:00 PM." """
    if (now.hour, now.minute) == (hour, minute):
        return f"It is {clock_words(hour, minute)} now."
    seconds = seconds_until(hour, minute, now)
    minutes = max(1, round(seconds / 60))  # whole minutes: seconds are too fine to hear
    midnight = (hour, minute) == (0, 0)
    tomorrow = not midnight and (now + timedelta(seconds=seconds)).date() != now.date()
    when = "midnight" if midnight else clock_words(hour, minute)
    return f"{how_long(minutes * 60)} until {when}{' tomorrow' if tomorrow else ''}."


def until(frame: MainFrame, argument: str) -> None:
    """/until [time]."""
    say = frame.review.speak_now
    text = argument.strip().replace(" ", "")
    found = parse_clock(text) if text else (0, 0)
    if found is None:
        say(USAGE)
        return
    say(until_text(*found, datetime.now()))
