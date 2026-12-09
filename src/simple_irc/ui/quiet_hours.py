"""Quiet hours (release 3.36).

  /quiethours 22:00 7:00    quiet mode is on by itself from 22:00 to 7:00 every
                            day: ordinary messages and joins are not spoken,
                            and their sounds do not play. Mentions, private
                            messages and important notices still are.
  /quiethours               says the hours, and whether it is quiet now
  /quiethours off           no quiet hours

Times are like /remind at: 22:00, 7:30, 10pm. Kept in the settings."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.ui.reminders import parse_clock

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = "Usage: /quiethours and two times, such as /quiethours 22:00 7:00, or /quiethours off."


def parse(value: str) -> tuple[int, int] | None:
    """(start, end) in minutes after midnight from "22:00-07:00", or None."""
    start, dash, end = value.partition("-")
    first, second = parse_clock(start), parse_clock(end)
    if not dash or first is None or second is None or first == second:
        return None
    return first[0] * 60 + first[1], second[0] * 60 + second[1]


def value_of(start: tuple[int, int], end: tuple[int, int]) -> str:
    return f"{start[0]:02d}:{start[1]:02d}-{end[0]:02d}:{end[1]:02d}"


def is_quiet(value: str, now: datetime) -> bool:
    """Whether now is inside the quiet hours."""
    found = parse(value) if value else None
    if found is None:
        return False
    start, end = found
    minute = now.hour * 60 + now.minute
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end  # across midnight


def command(frame: MainFrame, argument: str) -> None:
    """/quiethours."""
    say = frame.review.speak_now
    words = argument.lower().split()
    current = frame.settings.quiet_hours
    if not words:
        if not current:
            say(
                "No quiet hours are set. /quiethours and two times sets them, such as /quiethours 22:00 7:00."
            )
            return
        start, _, end = current.partition("-")
        now = "It is quiet now." if is_quiet(current, datetime.now()) else "It is not quiet now."
        say(f"Quiet hours are from {start} to {end}. {now} /quiethours off takes them away.")
        return
    if words == ["off"]:
        saved = frame.change_settings(quiet_hours="")
        say("No quiet hours now." if saved else "No quiet hours now. This could not be saved.")
        return
    if len(words) == 3 and words[1] in ("to", "-"):
        words = [words[0], words[2]]
    if len(words) != 2:
        say(USAGE)
        return
    start, end = parse_clock(words[0]), parse_clock(words[1])
    if start is None or end is None or start == end:
        say("Give two different times of day, such as /quiethours 22:00 7:00, or 10pm 7am.")
        return
    value = value_of(start, end)
    saved = frame.change_settings(quiet_hours=value)
    first, _, second = value.partition("-")
    told = f"Quiet hours are now from {first} to {second}, every day."
    say(told if saved else told + " This could not be saved.")
