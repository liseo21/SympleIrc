"""/countdown (release 4.22), /moon (release 4.23) and /morse (release 4.24).

/countdown 10    counts down out loud, a number a second, then a sound and "Go!"
/countdown stop  ends it early
/moon            tonight's moon: its phase, how much is lit, and the next full
                 or new moon; worked out here, nothing is asked of the internet
/morse hello     plays it as Morse code beeps; /morse stop ends it early"""

from __future__ import annotations

import math
import sys
import threading
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

# ---- /countdown ----

COUNTDOWN_USAGE = "Usage: /countdown 10 counts down from 10 (1 to 60); /countdown stop ends it."


class Countdown:
    """Counts down out loud, while the program runs (release 4.22)."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.timer: wx.CallLater | None = None
        self.number = 0

    @property
    def running(self) -> bool:
        return self.timer is not None and self.timer.IsRunning()

    def command(self, argument: str) -> None:
        say = self.frame.review.speak_now
        word = argument.strip().lower()
        if word == "stop":
            if self.running:
                self.stop()
                say("Countdown stopped.")
            else:
                say("No countdown is running.")
            return
        if word == "":
            start = 10
        elif word.isdigit() and 1 <= int(word) <= 60:
            start = int(word)
        else:
            say(COUNTDOWN_USAGE)
            return
        self.stop()
        self.number = start
        self.tick()

    def stop(self) -> None:
        if self.timer is not None:
            self.timer.Stop()
        self.timer = None

    def tick(self) -> None:
        self.timer = None
        if not self.frame:  # the window has closed
            return
        if self.number <= 0:
            self.frame.play_sound("notify")
            self.frame.review.speak_now("Go!")
            return
        self.frame.review.speak_now(str(self.number))
        self.number -= 1
        self.timer = wx.CallLater(1000, self.tick)


# ---- /moon ----

SYNODIC = 29.530588853  # days from one new moon to the next
NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=UTC)  # a known new moon
PHASES = (  # (up to this many days old, its name)
    (1.85, "New moon"),
    (5.54, "Waxing crescent"),
    (9.23, "First quarter"),
    (12.92, "Waxing gibbous"),
    (16.61, "Full moon"),
    (20.30, "Waning gibbous"),
    (23.99, "Last quarter"),
    (27.68, "Waning crescent"),
    (SYNODIC, "New moon"),
)


def moon_age(now: datetime) -> float:
    """Days since the last new moon."""
    return ((now - NEW_MOON).total_seconds() / 86400) % SYNODIC


def in_days(days: float) -> str:
    whole = round(days)
    if whole <= 0:
        return "today"
    return "tomorrow" if whole == 1 else f"in {whole} days"


def moon_text(now: datetime) -> str:
    """ "Waxing gibbous, 78 percent lit. Full moon in 4 days." """
    age = moon_age(now)
    name = next(n for limit, n in PHASES if age < limit)
    lit = round((1 - math.cos(2 * math.pi * age / SYNODIC)) / 2 * 100)
    to_full = (SYNODIC / 2 - age) % SYNODIC
    to_new = SYNODIC - age
    full_next = to_full < to_new
    if name in ("New moon", "Full moon"):  # it is that now: say the other one
        full_next = name == "New moon"
    following = f"Full moon {in_days(to_full)}" if full_next else f"New moon {in_days(to_new)}"
    return f"{name}, {lit} percent lit. {following}."


def moon(frame: MainFrame) -> None:
    frame.review.speak_now(moon_text(datetime.now(UTC)))


# ---- /morse ----

CODES = {
    "a": ".-", "b": "-...", "c": "-.-.", "d": "-..", "e": ".", "f": "..-.", "g": "--.", "h": "....",
    "i": "..", "j": ".---", "k": "-.-", "l": ".-..", "m": "--", "n": "-.", "o": "---", "p": ".--.",
    "q": "--.-", "r": ".-.", "s": "...", "t": "-", "u": "..-", "v": "...-", "w": ".--", "x": "-..-",
    "y": "-.--", "z": "--..", "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--",
    "?": "..--..", "!": "-.-.--", "'": ".----.", "/": "-..-.", "@": ".--.-.", "&": ".-...",
    ":": "---...", "=": "-...-", "+": ".-.-.", "-": "-....-", "(": "-.--.", ")": "-.--.-",
}  # fmt: skip
DOT = 80  # milliseconds: about 15 words a minute
PITCH = 700  # hertz
MAX_MORSE = 200  # letters
MORSE_USAGE = "Usage: /morse and some words plays them as Morse code beeps; /morse stop ends it."


def to_morse(text: str) -> list[str]:
    """Each word as its letters' codes: ["....", ".", ".-..", ".-..", "---", " ", ...]. A
    space between codes stands for a gap between words; what has no code is left out."""
    codes: list[str] = []
    for word in text.lower().split():
        letters = [CODES[c] for c in word if c in CODES]
        if letters:
            if codes:
                codes.append(" ")
            codes.extend(letters)
    return codes


def tones(codes: list[str]) -> list[tuple[int, int]]:
    """(hertz, milliseconds) to play, with 0 hertz for a silence."""
    played: list[tuple[int, int]] = []
    for index, code in enumerate(codes):
        if code == " ":
            played.append((0, DOT * 4))  # with the gaps either side, 7 dots between words
            continue
        for mark_index, mark in enumerate(code):
            played.append((PITCH, DOT if mark == "." else DOT * 3))
            if mark_index < len(code) - 1:
                played.append((0, DOT))  # between the dots and dashes of a letter
        if index < len(codes) - 1:
            played.append((0, DOT * 3))  # between letters
    return played


def beep(hertz: int, milliseconds: int) -> None:
    """Play one tone, or wait in silence. Using the system audio player."""
    import time
    if not hertz:
        time.sleep(milliseconds / 1000)
    elif sys.platform == "darwin":
        import subprocess
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from simple_irc.ui.sounds import write_tone_file

        with TemporaryDirectory() as folder:
            path = Path(folder) / "tone.wav"
            write_tone_file(path, [(hertz, milliseconds)])
            subprocess.run(["/usr/bin/afplay", str(path)], check=False, timeout=3)
    else:
        import winsound  # pyright: ignore[reportMissingModuleSource]

        winsound.Beep(hertz, milliseconds)


class Morse:
    """Plays Morse code in the background, so the program carries on (release 4.24)."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def command(self, argument: str) -> None:
        say = self.frame.review.speak_now
        text = argument.strip()
        if text.lower() == "stop":
            if self.running:
                self.stopping.set()
                say("Morse stopped.")
            else:
                say("No Morse is playing.")
            return
        if not text:
            say(MORSE_USAGE)
            return
        if sys.platform not in ("win32", "darwin"):
            say("/morse needs Windows.")
            return
        codes = to_morse(text[:MAX_MORSE])
        if not codes:
            say("Nothing there has a Morse code: letters, numbers and some punctuation do.")
            return
        self.stopping.set()  # one at a time: the last one stops
        if self.thread is not None:
            self.thread.join(1)
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.play, args=(tones(codes), self.stopping), daemon=True)
        self.thread.start()

    @staticmethod
    def play(played: list[tuple[int, int]], stopping: threading.Event) -> None:
        for hertz, milliseconds in played:
            if stopping.is_set():
                return
            beep(hertz, milliseconds)
