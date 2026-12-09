"""Reminders, and sending a message later (releases 3.23, 3.25 and 3.26).

  /remind 10m check the oven     in 10 minutes, says "Reminder: check the oven",
                                 with the mention sound, and lists it in
                                 Control+M's missed messages
  /remind at 15:30 call mum      at that time of day (today, or tomorrow if it
                                 has passed); 3pm and 3:30pm work too
  /remind every 1h stretch       every hour, until you cancel it
  /later 5m see you soon         sends "see you soon" in 5 minutes, to the
                                 channel or conversation you are in now
  /later at 9:00 good morning    sends it at that time of day
  /reminders                     says what is waiting, numbered
  /reminders cancel 2            cancels the second; /reminders cancel all, all

A time is minutes, hours and seconds, such as 10m, 1h, 1h30m, 90s, or just a
number for minutes; at most a day. Repeating needs at least a minute.

What is waiting is kept only while the program runs, unless you chose to keep
it (Window tab, release 3.25): then it is kept in reminders.json in the
settings folder. A reminder that came due while the program was closed is said
when it starts; a message for later that came due then is not sent late, and
you are told instead.

A message for later is not sent if you are no longer connected to that server,
or no longer in that channel; you are told instead."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.network import tells
from simple_irc.settings.paths import data_folder, write_safely

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.settings.settings_store import Settings
    from simple_irc.ui.main_window import MainFrame

log = logging.getLogger(__name__)

FILE_NAME = "reminders.json"
MAX_SECONDS = 24 * 60 * 60
MIN_EVERY = 60
MAX_WAITING = 50
MAX_TEXT = 2000
TIME = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$")
CLOCK = re.compile(r"^(\d{1,2})(?:[:.](\d{2}))?(am|pm)?$")
REMIND_USAGE = (
    "Usage: /remind and a time, then what to remind you of, such as /remind 10m check the oven, "
    "/remind at 15:30 call mum, or /remind every 1h stretch."
)
LATER_USAGE = (
    "Usage: /later and a time, then the message, such as /later 5m see you soon, or /later at 9:00 hello."
)
TIME_HELP = "Give the time as minutes, hours or seconds, such as 10m, 1h30m or 90s, at most a day."
CLOCK_HELP = "Give a time of day after at, such as 15:30, 9:05, 3pm or 3:30pm."
EVERY_HELP = "Give how often after every, such as every 30m or every 2h, from a minute to a day."


def parse_time(word: str) -> int | None:
    """Seconds from "10m", "1h30m", "90s" or "10" (minutes). None if it is not a time."""
    word = word.lower()
    if word.isdigit():
        seconds = int(word) * 60
    else:
        found = TIME.match(word)
        if found is None or not any(found.groups()):
            return None
        hours, minutes, secs = (int(part or 0) for part in found.groups())
        seconds = hours * 3600 + minutes * 60 + secs
    return seconds if 0 < seconds <= MAX_SECONDS else None


def parse_clock(word: str) -> tuple[int, int] | None:
    """(hour, minute) from "15:30", "9.05", "3pm", "3:30pm" or "9". None if it is not one."""
    found = CLOCK.match(word.lower())
    if found is None:
        return None
    hour, minute, half = int(found.group(1)), int(found.group(2) or 0), found.group(3)
    if minute > 59:
        return None
    if half:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if half == "pm" else 0)
    elif hour > 23:
        return None
    return hour, minute


def seconds_until(hour: int, minute: int, now: datetime) -> int:
    """Seconds from now to the next time the clock shows hour:minute (tomorrow if it has passed)."""
    then = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if then <= now:
        then += timedelta(days=1)
    return max(1, round((then - now).total_seconds()))


def how_long(seconds: float) -> str:
    """ "10 minutes", "1 hour and 30 minutes", "45 seconds"."""
    seconds = max(1, round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = []
    for count, name in ((hours, "hour"), (minutes, "minute"), (secs if not hours else 0, "second")):
        if count:
            parts.append(f"{count} {name}{'' if count == 1 else 's'}")
    return " and ".join(parts) if parts else "1 second"


@dataclass
class Waiting:
    """One reminder, or one message to send later."""

    text: str
    due: float  # time.time() when it is due
    server: str = ""  # for a message: the server's id, and where it goes
    place: str = ""
    every: int = 0  # a repeating reminder: seconds between them (release 3.26)
    timer: wx.CallLater | None = field(default=None, repr=False)

    def describe(self) -> str:
        left = how_long(self.due - time.time())
        if self.server:
            return f"to {self.place} in {left}: {self.text}"
        if self.every:
            return f"every {how_long(self.every)}, next in {left}: {self.text}"
        return f"reminder in {left}: {self.text}"

    def as_data(self) -> dict[str, object]:
        return {
            "text": self.text,
            "due": self.due,
            "server": self.server,
            "place": self.place,
            "every": self.every,
        }


@dataclass(frozen=True)
class When:
    """When something is to happen, as typed."""

    seconds: int  # from now
    every: int = 0
    clock: str = ""  # "15:30", for /remind at


def path() -> Path:
    return data_folder() / FILE_NAME


def from_data(raw: object) -> list[Waiting]:
    """What was kept, cleaned. Nothing if the file was damaged."""
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        text, due, server = item.get("text"), item.get("due"), item.get("server", "")
        place, every = item.get("place", ""), item.get("every", 0)
        if not isinstance(text, str) or not text.strip() or not isinstance(due, (int, float)):
            continue
        if not isinstance(server, str) or not isinstance(place, str) or bool(server) != bool(place):
            continue
        if (
            not isinstance(every, int)
            or isinstance(every, bool)
            or not (every == 0 or MIN_EVERY <= every <= MAX_SECONDS)
        ):
            continue
        if server and every:
            continue  # only reminders repeat
        found.append(Waiting(text[:MAX_TEXT], float(due), server, place, every))
    return found[:MAX_WAITING]


def load() -> list[Waiting]:
    try:
        return from_data(json.loads(path().read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, ValueError):
        return []


class Reminders:
    """/remind, /later and /reminders."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.waiting: list[Waiting] = []

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    # ---- keeping them when the program closes (release 3.25) ----

    def save(self) -> None:
        """Keep what is waiting, if you chose to; otherwise make sure nothing is kept."""
        try:
            if self.frame.settings.keep_reminders:
                write_safely(path(), json.dumps([item.as_data() for item in self.waiting], indent=1))
            else:
                path().unlink(missing_ok=True)
        except OSError:
            log.exception("Could not keep the reminders")

    def setting_changed(self, old: Settings) -> None:
        if old.keep_reminders != self.frame.settings.keep_reminders:
            self.save()
            tells.save_all(self.frame)  # /tell too (release 3.33)

    def load_kept(self) -> None:
        """The program has started: bring back what was kept, if you chose to keep it."""
        if not self.frame.settings.keep_reminders:
            return
        if tells.load_all(self.frame.connections):  # /tell too (release 3.33)
            self.frame.add_message("Your /tell messages are waiting again. /tell lists them.", speak=True)
        now = time.time()
        for item in load():
            if item.due > now:
                self.start(item, save=False)
                continue
            if item.server:
                self.frame.add_message(
                    f"Your message for later to {item.place} came due while the program was closed, "
                    f"so it was not sent: {item.text}",
                    speak=True,
                )
                continue
            self.frame.add_message(
                f"Reminder, due while the program was closed: {item.text}",
                speak=True,
                mention=True,
                sound="mention",
            )
            if item.every:
                steps = int((now - item.due) // item.every) + 1
                item.due += steps * item.every
                self.start(item, save=False)
        self.save()

    # ---- adding them ----

    def when(self, argument: str, usage: str, repeat: bool) -> tuple[When, str] | None:
        """When, and the words after it; or None, having said what is wrong."""
        words = argument.split()
        if len(words) < 2:
            self.say(usage)
            return None
        first = words[0].lower()
        if first == "at":
            clock_words = 1
            if len(words) > 2 and words[2].lower() in ("am", "pm"):
                clock_words = 2  # "3 pm"
            found = parse_clock("".join(words[1 : 1 + clock_words]))
            text = " ".join(words[1 + clock_words :])
            if found is None:
                self.say(CLOCK_HELP)
                return None
            hour, minute = found
            when = When(seconds_until(hour, minute, datetime.now()), clock=f"{hour}:{minute:02d}")
        elif first == "every":
            if not repeat:
                self.say("Only reminders repeat. Use /remind every.")
                return None
            seconds = parse_time(words[1])
            text = " ".join(words[2:])
            if seconds is None or seconds < MIN_EVERY:
                self.say(EVERY_HELP)
                return None
            when = When(seconds, every=seconds)
        else:
            seconds = parse_time(words[0])
            text = " ".join(words[1:])
            if seconds is None:
                self.say(TIME_HELP)
                return None
            when = When(seconds)
        if not text:
            self.say(usage)
            return None
        if len(self.waiting) >= MAX_WAITING:
            self.say(f"{MAX_WAITING} are already waiting. Cancel some with /reminders cancel.")
            return None
        return when, text[:MAX_TEXT]

    def start(self, item: Waiting, save: bool = True) -> None:
        if item not in self.waiting:
            self.waiting.append(item)
        delay = max(1, round(item.due - time.time()))
        item.timer = wx.CallLater(delay * 1000, self.fire, item)
        if save:
            self.save()

    @staticmethod
    def said_when(when: When) -> str:
        if when.clock:
            return f"At {when.clock}, in {how_long(when.seconds)}"
        return f"In {how_long(when.seconds)}"

    def remind(self, argument: str) -> None:
        """/remind time words, /remind at clock words, or /remind every time words."""
        found = self.when(argument, REMIND_USAGE, repeat=True)
        if found is None:
            return
        when, text = found
        self.start(Waiting(text, time.time() + when.seconds, every=when.every))
        if when.every:
            self.say(f"Every {how_long(when.every)}, I will remind you: {text}")
        else:
            self.say(f"{self.said_when(when)}, I will remind you: {text}")

    def later(self, argument: str) -> None:
        """/later time message: send it later, where you are now."""
        conn = self.frame.servers.active
        if conn is None or not conn.connected or not conn.channel or conn.channel.startswith("="):
            self.say("Go to a channel or conversation on a server you are connected to first.")
            return
        found = self.when(argument, LATER_USAGE, repeat=False)
        if found is None:
            return
        when, text = found
        self.start(Waiting(text, time.time() + when.seconds, conn.profile.id, conn.channel))
        self.say(f"{self.said_when(when)}, this goes to {conn.channel}: {text}")

    # ---- when they come due ----

    def fire(self, item: Waiting) -> None:
        """A reminder or message is due."""
        if item not in self.waiting:
            return  # cancelled
        if item.every:
            item.due = max(item.due + item.every, time.time() + MIN_EVERY / 2)
            self.start(item)  # the next one
        else:
            self.waiting.remove(item)
            self.save()
        if not item.server:
            self.frame.add_message(f"Reminder: {item.text}", speak=True, mention=True, sound="mention")
            return
        conn = next(
            (c for c in self.frame.connections if c.profile.id == item.server and c.connected),
            None,
        )
        place = conn.find_place(item.place) if conn is not None else None
        if conn is None or place is None:
            self.frame.add_message(
                f"Your message for later was not sent, as you are no longer in {item.place}: {item.text}",
                speak=True,
            )
            return
        self.send(conn, place, item.text)

    def send(self, conn: ServerConnection, place: str, text: str) -> None:
        """Send it as if you had typed it there, and say that it went."""
        if not conn.send_chat(place, text):
            return
        private = place[:1] not in ("#", "&")
        logged = f"{conn.nick}: {text}"
        shown = f"You to {place}: {text}" if private else conn.channel_label(place, f"You: {text}")
        conn.show_own(shown, place, logged)
        self.say(f"Sent your message for later to {place}.")

    # ---- /reminders ----

    def command(self, argument: str) -> None:
        """/reminders, or /reminders cancel number or all."""
        words = argument.lower().split()
        if not words:
            if not self.waiting:
                self.say("Nothing is waiting. /remind and /later add some.")
                return
            listed = ". ".join(f"{n}, {item.describe()}" for n, item in enumerate(self.waiting, 1))
            count = len(self.waiting)
            self.say(f"{count} waiting: {listed}. /reminders cancel and a number cancels one.")
            return
        if words[0] != "cancel" or len(words) != 2:
            self.say("Usage: /reminders, /reminders cancel and a number, or /reminders cancel all.")
            return
        if words[1] == "all":
            for item in list(self.waiting):
                self.cancel(item, save=False)
            self.save()
            self.say("Cancelled them all.")
            return
        if not words[1].isdigit() or not 1 <= int(words[1]) <= len(self.waiting):
            self.say(f"There is no number {words[1]}. /reminders lists them.")
            return
        item = self.waiting[int(words[1]) - 1]
        self.cancel(item)
        self.say(f"Cancelled: {item.text}")

    def cancel(self, item: Waiting, save: bool = True) -> None:
        if item.timer is not None:
            item.timer.Stop()
        self.waiting.remove(item)
        if save:
            self.save()

    def stop_all(self) -> None:
        """The window is closing: nothing more fires. What you chose to keep stays kept."""
        for item in self.waiting:
            if item.timer is not None:
                item.timer.Stop()
        self.waiting = []
