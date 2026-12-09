"""Reminders, and sending a message later (release 3.23).

  /remind 10m check the oven   in 10 minutes, says "Reminder: check the oven",
                               with the mention sound, and lists it in
                               Control+M's missed messages
  /later 5m see you soon       sends "see you soon" in 5 minutes, to the
                               channel or conversation you are in now
  /reminders                   says what is waiting, numbered
  /reminders cancel 2          cancels the second; /reminders cancel all, all

A time is minutes, hours and seconds, such as 10m, 1h, 1h30m, 90s, or just a
number for minutes; at most a day. What is waiting is kept only while the
program runs. A message for later is not sent if you are no longer connected
to that server, or no longer in that channel; you are told instead."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

MAX_SECONDS = 24 * 60 * 60
MAX_WAITING = 50
TIME = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$")
REMIND_USAGE = "Usage: /remind and a time, then what to remind you of, such as /remind 10m check the oven."
LATER_USAGE = "Usage: /later and a time, then the message, such as /later 5m see you soon."
TIME_HELP = "Give the time as minutes, hours or seconds, such as 10m, 1h30m or 90s, at most a day."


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
    due: float  # time.monotonic() when it is due
    conn: ServerConnection | None = None  # for a message: the server, and where
    place: str = ""
    timer: wx.CallLater | None = field(default=None, repr=False)

    def describe(self) -> str:
        left = how_long(self.due - time.monotonic())
        if self.conn is None:
            return f"reminder in {left}: {self.text}"
        return f"to {self.place} in {left}: {self.text}"


class Reminders:
    """/remind, /later and /reminders."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.waiting: list[Waiting] = []

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    def split(self, argument: str, usage: str) -> tuple[int, str] | None:
        """The time and the words after it, or None, having said what is wrong."""
        when, _, text = argument.strip().partition(" ")
        text = text.strip()
        if not when or not text:
            self.say(usage)
            return None
        seconds = parse_time(when)
        if seconds is None:
            self.say(TIME_HELP)
            return None
        if len(self.waiting) >= MAX_WAITING:
            self.say(f"{MAX_WAITING} are already waiting. Cancel some with /reminders cancel.")
            return None
        return seconds, text

    def start(self, item: Waiting, seconds: int) -> None:
        self.waiting.append(item)
        item.timer = wx.CallLater(seconds * 1000, self.fire, item)

    def remind(self, argument: str) -> None:
        """/remind time words."""
        found = self.split(argument, REMIND_USAGE)
        if found is None:
            return
        seconds, text = found
        self.start(Waiting(text, time.monotonic() + seconds), seconds)
        self.say(f"In {how_long(seconds)}, I will remind you: {text}")

    def later(self, argument: str) -> None:
        """/later time message: send it later, where you are now."""
        conn = self.frame.servers.active
        if conn is None or not conn.connected or not conn.channel or conn.channel.startswith("="):
            self.say("Go to a channel or conversation on a server you are connected to first.")
            return
        found = self.split(argument, LATER_USAGE)
        if found is None:
            return
        seconds, text = found
        self.start(Waiting(text, time.monotonic() + seconds, conn, conn.channel), seconds)
        self.say(f"In {how_long(seconds)}, this goes to {conn.channel}: {text}")

    def fire(self, item: Waiting) -> None:
        """A reminder or message is due."""
        if item not in self.waiting:
            return  # cancelled
        self.waiting.remove(item)
        conn = item.conn
        if conn is None:
            self.frame.add_message(f"Reminder: {item.text}", speak=True, mention=True, sound="mention")
            return
        here = conn in self.frame.connections and conn.connected
        place = conn.find_place(item.place) if here else None
        if place is None:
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
                self.cancel(item)
            self.say("Cancelled them all.")
            return
        if not words[1].isdigit() or not 1 <= int(words[1]) <= len(self.waiting):
            self.say(f"There is no number {words[1]}. /reminders lists them.")
            return
        item = self.waiting[int(words[1]) - 1]
        self.cancel(item)
        self.say(f"Cancelled: {item.text}")

    def cancel(self, item: Waiting) -> None:
        if item.timer is not None:
            item.timer.Stop()
        self.waiting.remove(item)

    def stop_all(self) -> None:
        """The window is closing: nothing more fires."""
        for item in list(self.waiting):
            self.cancel(item)
