"""Telling you when a new version is out (release 2.0). In settings, on the
Privacy tab: "Tell me when a new version is out", off at first.

Once a day it asks one fixed web address, UPDATE_ADDRESS in app_info.py, for
the latest version number: a short text such as 2.1, and nothing else. If that
is newer than this copy, the messages say so, once for each new version. It
never downloads or runs anything by itself; UPDATE_PAGE, if there is one, is
only said, for you to open.

/update asks straight away, and always says what it found.

Until UPDATE_ADDRESS is filled in, there is nothing to ask: the checkbox is not
shown, and /update says so. Only an https address is ever asked, the answer may
be at most MAX_ANSWER bytes, and nothing about you is sent beyond the program's
name and version, as any web request sends."""

from __future__ import annotations

import logging
import re
import ssl
import threading
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc import app_info
from simple_irc.settings.paths import data_folder, write_safely

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

log = logging.getLogger(__name__)

STATE_FILE = "update_check.txt"  # when it last asked, and the newest version it told you about
CHECK_EVERY = timedelta(days=1)
FIRST_LOOK = 60  # seconds after the program starts
LOOK_EVERY = 60 * 60  # seconds between looks at whether a day has passed
TIMEOUT = 15  # seconds to wait for the answer
MAX_ANSWER = 200  # bytes

NO_ADDRESS = "This copy of the program has no address to check for a new version at."
CHECKING = "Checking for a new version."
VERSION_PATTERN = re.compile(r"\d{1,4}(?:\.\d{1,4}){0,3}")


def parse_version(text: str) -> tuple[int, ...] | None:
    """2.1 becomes (2, 1); anything that is not just a version number is None."""
    text = text.strip()
    if not VERSION_PATTERN.fullmatch(text):
        return None
    return tuple(int(part) for part in text.split("."))


def is_newer(latest: tuple[int, ...], current: tuple[int, ...]) -> bool:
    """Whether latest comes after current; 2.0 and 2.0.0 are the same."""
    size = max(len(latest), len(current))
    return latest + (0,) * (size - len(latest)) > current + (0,) * (size - len(current))


def fetch(address: str) -> str:
    """The text at address. Raises ValueError or OSError if it cannot be had safely."""
    if not address.lower().startswith("https://"):
        raise ValueError("the address is not https")
    request = urllib.request.Request(address, headers={"User-Agent": f"SimpleIRC/{app_info.VERSION}"})
    with urllib.request.urlopen(request, timeout=TIMEOUT, context=ssl.create_default_context()) as answer:
        if not answer.geturl().lower().startswith("https://"):
            raise ValueError("the address sent it on to one that is not https")
        data = answer.read(MAX_ANSWER + 1)
    if len(data) > MAX_ANSWER:
        raise ValueError("the answer is too long to be a version number")
    return data.decode("utf-8", errors="replace")


def state_file() -> Path:
    return data_folder() / STATE_FILE


def load_state(path: Path | None = None) -> tuple[datetime | None, str]:
    """(when it last asked, the newest version it told you about)."""
    try:
        lines = (path or state_file()).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None, ""
    try:
        asked = datetime.fromisoformat(lines[0].strip()) if lines else None
    except ValueError:
        asked = None
    told = lines[1].strip() if len(lines) > 1 and parse_version(lines[1]) else ""
    return asked, told


def save_state(asked: datetime | None, told: str, path: Path | None = None) -> None:
    try:
        write_safely(path or state_file(), f"{asked.isoformat() if asked else ''}\n{told}\n")
    except OSError as error:
        log.warning("Could not save when the update check last asked: %s", error)


def describe_new(latest: str) -> str:
    page = f" It is at {app_info.UPDATE_PAGE}." if app_info.UPDATE_PAGE else ""
    return f"Version {latest} of Simple IRC Client is out; you have {app_info.VERSION}.{page}"


class UpdateCheck:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.busy = False
        self.lock = threading.Lock()
        self.fetch: Callable[[str], str] = fetch  # tests put in a pretend one
        self.run: Callable[[Callable[[], None]], None] = self.in_background  # tests run it straight away
        self.now: Callable[[], datetime] = datetime.now
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, lambda event: self.look(), self.timer)
        self.timer.StartOnce(FIRST_LOOK * 1000)

    @staticmethod
    def in_background(work: Callable[[], None]) -> None:
        threading.Thread(target=work, name="simple-irc update check", daemon=True).start()

    def look(self) -> None:
        """Now and then: ask, if it is switched on and a day has passed since it last asked."""
        self.timer.Start(LOOK_EVERY * 1000)
        if not self.frame.settings.check_updates or not app_info.UPDATE_ADDRESS:
            return
        asked, _ = load_state()
        now = self.now()
        if asked is None or asked > now or now - asked >= CHECK_EVERY:
            self.ask(by_hand=False)

    def command(self, argument: str = "") -> None:
        """/update: ask now, even with the checkbox off, as you asked."""
        if not app_info.UPDATE_ADDRESS:
            self.frame.add_message(NO_ADDRESS, speak=True)
            return
        self.frame.add_message(CHECKING, speak=True)
        self.ask(by_hand=True)

    def ask(self, by_hand: bool) -> None:
        with self.lock:
            if self.busy:
                return
            self.busy = True
        address = app_info.UPDATE_ADDRESS
        self.run(lambda: self.answer(address, by_hand))

    def answer(self, address: str, by_hand: bool) -> None:
        """Runs in the background: asks, and says what it found."""
        try:
            try:
                text = self.fetch(address)
            except (OSError, ValueError) as error:
                log.warning("Could not check for a new version: %s", error)
                if by_hand:
                    self.frame.add_message(f"Could not check for a new version: {error}.", speak=True)
                return
            _, told = load_state()
            save_state(self.now(), told)
            latest = parse_version(text)
            if latest is None:
                log.warning("The update address did not answer with a version number")
                if by_hand:
                    self.frame.add_message(
                        "Could not check for a new version: no version number.", speak=True
                    )
                return
            number = ".".join(str(part) for part in latest)
            current = parse_version(app_info.VERSION) or ()
            if is_newer(latest, current):
                if by_hand or number != told:
                    self.frame.add_message(describe_new(number), speak=True)
                    save_state(self.now(), number)
            elif by_hand:
                self.frame.add_message(f"You have the newest version, {app_info.VERSION}.", speak=True)
        finally:
            with self.lock:
                self.busy = False

    def stop(self) -> None:
        self.timer.Stop()
