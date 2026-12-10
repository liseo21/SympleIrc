"""The time every hour (release 4.18), days until a date (/days, release 4.19),
and a focus timer (/pomodoro, release 4.20).

  With "Say the time every hour" ticked on the Notifications tab (off at
  first), the program says the time on the hour: "It is 3 PM." Not in your
  quiet hours, and not in quiet mode.

  /days 25 dec         days until then: "15 days until Friday 25 December";
                       next year's if it has passed; also dec 25, 25/12 and
                       25 december 2027; /days alone counts to the year's end
  /pomodoro start      25 minutes of work, then 5 of break, again and again,
                       with a sound and a word at each change
  /pomodoro 50 10      your own minutes of work and break
  /pomodoro            where you are; /pomodoro stop ends it"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

import wx

from simple_irc.ui import speech
from simple_irc.ui.clock_rejoin_ops import DAYS, MONTHS
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

# ---- the time every hour ----


def hour_words(hour: int) -> str:
    """ "It is 3 PM.", "It is noon.", "It is midnight." """
    if hour == 0:
        return "It is midnight."
    if hour == 12:
        return "It is noon."
    return f"It is {hour % 12} {'AM' if hour < 12 else 'PM'}."


def until_next_hour(now: datetime) -> float:
    """Seconds from now to just after the next hour starts."""
    following = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return (following - now).total_seconds() + 1


class HourChime:
    """Says the time on the hour, with the setting on (release 4.18)."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.timer: wx.CallLater | None = None
        self.apply_setting()

    def apply_setting(self) -> None:
        """Start or stop, to follow the setting."""
        wanted = self.frame.settings.hourly_time
        running = self.timer is not None and self.timer.IsRunning()
        if wanted and not running:
            self.timer = wx.CallLater(int(until_next_hour(datetime.now()) * 1000), self.chime)
        elif not wanted and running and self.timer is not None:
            self.timer.Stop()
            self.timer = None

    def chime(self) -> None:
        self.timer = None
        if not self.frame:  # the window has closed
            return
        settings = self.frame.settings
        if not settings.hourly_time:
            return
        if not settings.quiet_mode and not self.frame.quiet_now():
            speech.say(hour_words(datetime.now().hour), interrupt=False, braille=settings.braille)
        self.apply_setting()  # the next hour


# ---- days until a date ----

MONTH_NAMES = {name.lower()[:3]: number for number, name in enumerate(MONTHS, 1)}
DAY_MONTH = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)\.?(?:\s+(\d{4}))?$")
MONTH_DAY = re.compile(r"^([a-z]+)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?(?:\s+(\d{4}))?$")
NUMBERS = re.compile(r"^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}))?$")  # day first: 25/12
DAYS_USAGE = (
    "Usage: /days and a date, such as /days 25 dec, /days dec 25, /days 25/12 or /days 25 december 2027; "
    "/days alone counts to the end of the year."
)


def parse_date(text: str, today: date) -> tuple[date, bool] | None:
    """(the date, whether a year was given), or None if it is not a date."""
    text = " ".join(text.lower().split())
    day = month = year = None
    if found := DAY_MONTH.match(text):
        day, month, year = int(found.group(1)), MONTH_NAMES.get(found.group(2)[:3]), found.group(3)
    elif found := MONTH_DAY.match(text):
        day, month, year = int(found.group(2)), MONTH_NAMES.get(found.group(1)[:3]), found.group(3)
    elif found := NUMBERS.match(text):
        day, month, year = int(found.group(1)), int(found.group(2)), found.group(3)
    if day is None or month is None:
        return None
    try:
        when = date(int(year) if year else today.year, month, day)
    except ValueError:
        return None  # 31 February, month 13
    if not year and when < today:
        try:
            when = when.replace(year=today.year + 1)  # passed this year: next year's
        except ValueError:
            return None  # 29 February, and next year has none
    return when, bool(year)


def date_words(when: date, today: date) -> str:
    """ "Friday 25 December", with the year when it is not this year."""
    year = f" {when.year}" if when.year != today.year else ""
    return f"{DAYS[when.weekday()]} {when.day} {MONTHS[when.month - 1]}{year}"


def days_text(argument: str, today: date) -> str:
    """What you hear for /days argument."""
    if argument.strip():
        found = parse_date(argument, today)
        if found is None:
            return DAYS_USAGE
        when = found[0]
    else:
        when = date(today.year, 12, 31)
    gap = (when - today).days
    words = date_words(when, today)
    if gap == 0:
        return f"{words} is today."
    if gap < 0:
        return f"{words} was {-gap} day{'' if gap == -1 else 's'} ago."
    if gap == 1:
        return f"{words} is tomorrow."
    weeks = ""
    if 14 <= gap < 365:  # weeks help for a few weeks or months, not for years
        rest = gap % 7
        weeks = f", or {gap // 7} weeks" + (f" and {rest} day{'' if rest == 1 else 's'}" if rest else "")
    return f"{gap} days until {words}{weeks}."


def days(frame: MainFrame, argument: str) -> None:
    """/days [date]."""
    frame.review.speak_now(days_text(argument, date.today()))


# ---- a focus timer ----

WORK, BREAK = 25, 5
POMODORO_USAGE = (
    "Usage: /pomodoro start for 25 minutes of work and 5 of break; /pomodoro 50 10 for your own; "
    "/pomodoro alone says where you are; /pomodoro stop ends it."
)


class Pomodoro:
    """Work, then a break, again and again, while the program runs (release 4.20)."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.timer: wx.CallLater | None = None
        self.working = True
        self.work, self.rest = WORK, BREAK
        self.ends = 0.0
        self.rounds = 0  # work times finished

    @property
    def running(self) -> bool:
        return self.timer is not None and self.timer.IsRunning()

    def command(self, argument: str) -> None:
        say = self.frame.review.speak_now
        words = argument.lower().split()
        if not words:
            if not self.running:
                say("No pomodoro is running. " + POMODORO_USAGE.removeprefix("Usage: "))
                return
            what = "work" if self.working else "break"
            left = how_long(max(1, self.ends - time.time()))
            done = f"{self.rounds} round{'' if self.rounds == 1 else 's'} done"
            say(f"{what.capitalize()}: {left} left. {done}.")
            return
        if words == ["stop"]:
            if self.running and self.timer is not None:
                self.timer.Stop()
                self.timer = None
                say(f"Pomodoro stopped, after {self.rounds} round{'' if self.rounds == 1 else 's'}.")
            else:
                say("No pomodoro is running.")
            return
        if words == ["start"]:
            work, rest = WORK, BREAK
        elif len(words) <= 2 and all(w.isdigit() for w in words):
            work = int(words[0])
            rest = int(words[1]) if len(words) == 2 else BREAK
            if not (1 <= work <= 180 and 1 <= rest <= 60):
                say("Work can be 1 to 180 minutes, and a break 1 to 60.")
                return
        else:
            say(POMODORO_USAGE)
            return
        self.start(work, rest)
        say(f"Pomodoro started: {how_long(work * 60)} of work, then {how_long(rest * 60)} of break.")

    def start(self, work: int, rest: int) -> None:
        if self.timer is not None:
            self.timer.Stop()
        self.work, self.rest, self.rounds = work, rest, 0
        self.begin(working=True)

    def begin(self, working: bool) -> None:
        self.working = working
        minutes = self.work if working else self.rest
        self.ends = time.time() + minutes * 60
        self.timer = wx.CallLater(minutes * 60 * 1000, self.change)

    def change(self) -> None:
        """A work time or a break is over: the other begins, with a sound and a word."""
        self.timer = None
        if not self.frame:
            return
        if self.working:
            self.rounds += 1
            told = f"Break time: {how_long(self.rest * 60)}. Round {self.rounds} done."
        else:
            told = f"Back to work: {how_long(self.work * 60)}."
        self.begin(working=not self.working)
        self.frame.play_sound("notify")
        self.frame.add_message(told, speak=True)
