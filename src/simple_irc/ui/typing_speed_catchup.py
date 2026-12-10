"""Who is typing (/typing, release 3.60), a faster or slower voice (/faster and
/slower, release 3.61), and catching up on a channel (/catchup, release 3.62).

  /typing     who is typing in the channel or conversation you are in right
              now, on servers that share it (IRCv3 typing)
  /faster     Alt+Shift+F: the program's own Windows voice a step faster;
  /slower     Alt+Shift+S: a step slower. Kept, like the Speech tab's speed.
              A screen reader keeps its own speed.
  /catchup    what was said in the channel you are in while you were last away
              from it: how many messages, from whom, and whether any mentioned
              you. The window checks where your typing goes each time it is
              idle, as drafts.py does."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import wx

from simple_irc.network.irc_events import TYPING_FRESH
from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui import speech
from simple_irc.ui.buffers_support import Key
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

RATE_STEP = 10


def names(people: list[str]) -> str:
    return people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]


def typing(frame: MainFrame) -> None:
    """/typing."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    place = conn.channel
    now = time.monotonic()
    if place[:1] in ("#", "&"):
        found = conn.events.channel_typing.get(irc_lower(place), {})
        people = sorted((nick for when, nick in found.values() if now - when < TYPING_FRESH), key=str.lower)
    else:
        when = conn.events.typing.get(irc_lower(place))
        people = [place] if when is not None and now - when < TYPING_FRESH else []
    if not people:
        say(f"No one is typing in {place} right now.")
    else:
        say(f"{names(people)} {'is' if len(people) == 1 else 'are'} typing in {place}.")


def change_speed(frame: MainFrame, step: int) -> None:
    """/faster and /slower."""
    say = frame.review.speak_now
    settings = frame.settings
    if settings.speak_with not in speech.ENGINES:
        say("Your screen reader keeps its own speed. These change a Windows voice, chosen on the Speech tab.")
        return
    rate = max(0, min(100, settings.voice_rate + step))
    if rate == settings.voice_rate:
        say("Already the fastest." if step > 0 else "Already the slowest.")
        return
    frame.change_settings(voice_rate=rate)
    say(f"{'Faster' if step > 0 else 'Slower'}: speed {rate} of 100.")


class Catchup:
    """When you last left and came back to each window, for /catchup."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.where: Key | None = None
        self.before: Key | None = None  # the channel or conversation you were in before, for /back
        self.left: dict[Key, float] = {}
        self.arrived: dict[Key, float] = {}

    def on_idle(self, event: wx.IdleEvent) -> None:
        event.Skip()
        self.check()

    def check(self) -> None:
        now = self.frame.buffers.typing_key()
        if now == self.where:
            return
        moment = time.time()
        if self.where is not None:
            self.left[self.where] = moment
            if self.where[1]:  # a channel or conversation, not just a server
                self.before = self.where
        if now is not None:
            self.arrived[now] = moment
        self.where = now

    def command(self) -> None:
        """/catchup."""
        frame = self.frame
        say = frame.review.speak_now
        self.check()
        conn = frame.servers.active
        if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
            say("Go to a channel first.")
            return
        place = conn.channel
        key = (conn.profile.id, irc_lower(place))
        since = self.left.get(key)
        if since is None:
            say(f"You have not been away from {place} since the program started.")
            return
        until = self.arrived.get(key, time.time())
        away = how_long(max(until - since, 1))
        said = [nick for when, nick in conn.spoken.get(irc_lower(place), ()) if since <= when < until]
        mentions = sum(1 for when in conn.mentioned.get(irc_lower(place), ()) if since <= when < until)
        if not said:
            say(f"Nothing was said in {place} while you were away, {away}.")
            return
        counts: dict[str, int] = {}
        for nick in said:
            counts[nick] = counts.get(nick, 0) + 1
        who = ", ".join(f"{nick} {count}" for nick, count in sorted(counts.items(), key=lambda kv: -kv[1]))
        messages = "1 message" if len(said) == 1 else f"{len(said)} messages"
        mentioned = (
            "" if not mentions else (" 1 mentioned you." if mentions == 1 else f" {mentions} mentioned you.")
        )
        say(f"While you were away from {place}, {away}: {messages}, from {who}.{mentioned}")
