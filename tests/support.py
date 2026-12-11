"""Shared helpers for the tests.

Importing this module first does three things:
- puts the program's src folder on the import path, so tests can import it;
- points APPDATA at a throwaway folder, so no test ever touches your real
  settings, scripts, sounds or connection log;
- keeps the update check from ever asking the internet.

Run every test from the project folder with:
    python -m unittest discover -s tests
"""

import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SRC = str(ROOT / "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

TEST_APPDATA = tempfile.mkdtemp(prefix="simpleirc-tests-")
os.environ["APPDATA"] = TEST_APPDATA
os.environ["USERPROFILE"] = TEST_APPDATA  # so received files (DCC) never go in your real Downloads

# Exercise encryption on macOS without creating items in the user's Keychain.
if sys.platform == "darwin":
    from cryptography.fernet import Fernet

    from simple_irc.settings import secret

    _test_cipher = Fernet(Fernet.generate_key())

    def _test_mac_cipher(create: bool) -> Fernet:
        return _test_cipher

    secret.mac_cipher = _test_mac_cipher

# Imported after the path is set up.
from simple_irc.network.server_connection import ServerConnection  # noqa: E402
from simple_irc.settings.settings_store import (  # noqa: E402
    DEFAULT_PROFILE,
    DEFAULT_SETTINGS,
    ServerProfile,
)
from simple_irc.ui.update_check import UpdateCheck  # noqa: E402


def keep_update_check_offline() -> None:
    """Since release 3.1 the update check has a real address (GitHub). No test may
    ask the internet, and nothing may answer late into a window already closed:
    every window's update check gets a pretend answer, there and then. Tests of
    the update check itself put in their own."""
    first_init = UpdateCheck.__init__

    def offline_init(self: UpdateCheck, frame) -> None:
        first_init(self, frame)

        def fetch(address: str) -> str:
            raise OSError("tests never ask the internet")

        self.fetch = fetch
        self.run = lambda work: work()

    UpdateCheck.__init__ = offline_init


keep_update_check_offline()


def keep_media_local() -> None:
    """Since release 3.99 the program asks Windows, through PowerShell, what plays.
    No test may: one that switches on "Tell me when the song playing changes"
    would otherwise really ask, and the answer could come late, into a window
    already closed. Everything is asked at once, and Windows always refuses.
    Tests of asking itself use REAL_ASK_WINDOWS and REAL_IN_BACKGROUND."""
    from simple_irc.ui import now_playing

    def refuse(script: str = "") -> str:
        raise OSError("tests never ask Windows")

    def at_once(script, then, *, mac_script="") -> None:
        try:
            output, problem = now_playing.ask_windows(script), ""
        except OSError as error:
            output, problem = "", str(error)
        then(output, problem)

    now_playing.ask_windows = refuse
    now_playing.in_background = at_once


from simple_irc.ui import now_playing as _now_playing  # noqa: E402

REAL_ASK_WINDOWS = _now_playing.ask_windows
REAL_IN_BACKGROUND = _now_playing.in_background
keep_media_local()


class PretendVolume:
    """Since release 4.13 /volume changes the computer's real volume. No test may:
    every test gets this instead, at 50 and not muted until a test changes it."""

    level = 50
    muted = False

    def __enter__(self):
        return PretendVolume  # changes stay, as on a real computer

    def __exit__(self, *details) -> None:
        pass


from simple_irc.ui import battery_volume as _battery_volume  # noqa: E402

REAL_VOLUME = _battery_volume.Volume
_battery_volume.Volume = PretendVolume  # type: ignore[misc]
_battery_volume.system_volume = lambda: _battery_volume.Volume()


class Message:
    """One line the program showed, with everything it said about it."""

    def __init__(self, text, speak, chat, mention, sound, skippable, source):
        self.text = text
        self.speak = speak
        self.chat = chat
        self.mention = mention
        self.sound = sound
        self.skippable = skippable
        self.source = source
        self.place: str | None = None
        self.when = None
        self.hidden = False
        self.ref: Any = None  # a MessageRef, or None (releases 3.5 to 3.7)
        self.who: Any = None  # (who sent it, the line without the name), releases 4.25 and 4.26

    def __repr__(self):
        return f"Message({self.text!r})"


class FakeFrame:
    """Stands in for the main window, recording what a connection asks it to do."""

    def __init__(self, **settings):
        self.settings = replace(DEFAULT_SETTINGS, **settings)
        self.connections: list[ServerConnection] = []
        self.active: ServerConnection | None = None  # the server you are typing to
        self.messages: list[Message] = []
        self.links = []
        self.script_events = []

    def add_message(
        self,
        text,
        speak=False,
        chat=False,
        mention=False,
        sound=None,
        skippable=False,
        source=None,
        place=None,
        when=None,
        hidden=False,
        ref=None,
        who=None,
    ):
        if source is not None and len(self.connections) > 1:
            text = source.name + ", " + text
        message = Message(text, speak, chat, mention, sound, skippable, source)
        message.place = place  # the channel or conversation whose window it goes in
        message.when = when  # the server's time for it (IRCv3 server-time), or None for now
        message.hidden = hidden  # kept only in the review buffer (/channelnoise)
        message.ref = ref  # which message it is (message_refs.py, releases 3.5 to 3.7)
        message.who = who  # (who sent it, the line without the name), releases 4.25 and 4.26
        self.messages.append(message)

    def replace_message(self, server, msgid, text):
        self.replaced = [*getattr(self, "replaced", []), (server, msgid, text)]

    def channel_renamed(self, conn, old, new):
        self.renamed = [*getattr(self, "renamed", []), (old, new)]

    def add_links(self, urls, nick, where, server):
        self.links.append((urls, nick, where, server))

    def fire_script_event(self, event, **ctx):
        self.script_events.append((event, ctx))

    chosen_file = ""  # what choose_file answers

    def spoke(self, conn, place):
        pass

    def moved_to(self, conn, place, count, mentions):
        self.moves = [*getattr(self, "moves", []), (place, count, mentions)]

    def typing_click(self, source, place, nick):
        self.clicks = [*getattr(self, "clicks", []), (place, nick)]

    def away_changed(self, conn, away):
        self.away_changes = [*getattr(self, "away_changes", []), away]

    def show_channel_settings(self, conn, state):
        self.channel_settings_shown = [*getattr(self, "channel_settings_shown", []), state]

    def show_whois(self, conn, info):
        self.whois_shown = [*getattr(self, "whois_shown", []), info]

    def give_back(self, conn, channel, text, reason):
        self.given_back = [*getattr(self, "given_back", []), (channel, text, reason)]

    def offer_channel_key(self, conn, channel, key):
        self.offered_keys = [*getattr(self, "offered_keys", []), (channel, key)]

    def choose_file(self, prompt):
        self.file_prompt = prompt
        return self.chosen_file

    def texts(self):
        return [m.text for m in self.messages]

    def last(self):
        return self.messages[-1]


def make_profile(**changes):
    return replace(DEFAULT_PROFILE, **{"id": "test0001", **changes})


class RecordingConnection(ServerConnection):
    """A ServerConnection with no network: lines it sends are kept in sent."""

    frame: FakeFrame  # pyright: ignore[reportIncompatibleVariableOverride]

    def __init__(self, frame: FakeFrame, profile: ServerProfile) -> None:
        super().__init__(frame, profile)
        self.sent: list[str] = []

    def send_raw(self, line: str) -> None:
        self.sent.append(line)


def make_connection(frame: FakeFrame | None = None, **profile_changes) -> RecordingConnection:
    """A connection with no network, belonging to frame (a new FakeFrame if none)."""
    frame = frame or FakeFrame()
    conn = RecordingConnection(frame, make_profile(**profile_changes))
    frame.connections.append(conn)
    return conn


def registered(conn: RecordingConnection, channels=("#test",)):
    """Make a connection look welcomed and in some channels."""
    conn.handle_line(f":irc.example.net 001 {conn.nick} :Welcome")
    for channel in channels:
        conn.handle_line(f":{conn.nick}!u@h JOIN {channel}")
    conn.sent.clear()
    conn.frame.messages.clear()
    conn.frame.script_events.clear()
    return conn


def typed_command_names() -> set[str]:
    """Every slash command the program handles: the ones TypedCommands.handle
    checks for by name, and every server command."""
    import inspect
    import re

    from simple_irc.network.connection_commands import CONNECTION_COMMANDS
    from simple_irc.ui.typed_commands import TypedCommands

    source = inspect.getsource(TypedCommands.handle)
    names = set(re.findall(r'command == "(\w+)"', source))
    for group in re.findall(r"command in \(([^)]*)\)", source):
        names |= set(re.findall(r'"(\w+)"', group))
    return names | set(CONNECTION_COMMANDS)


# Release 4.24: /morse never beeps aloud in a test. What it would have played is kept.
from simple_irc.ui import countdown_moon_morse as _morse  # noqa: E402

BEEPS: list[tuple[int, int]] = []
REAL_BEEP = _morse.beep
_morse.beep = lambda hertz, milliseconds: BEEPS.append((hertz, milliseconds))
