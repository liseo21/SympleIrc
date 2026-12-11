"""What scripts are allowed to do to the client. There is deliberately no way
to run programs or touch files. Also the scripts folder and the sample script."""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import strip_codes
from simple_irc.settings.paths import data_folder
from simple_irc.ui import sounds, speech

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame


def scripts_folder() -> Path:
    return data_folder() / "scripts"


MAX_REPORT = 200  # characters of a script error shown (release 9.1)
REPORT_GAP = 10  # seconds between spoken errors from one script
EXAMPLE_SCRIPT = """; Example extension script for Simple IRC Client.
;
; This file is called example.txt, so it is NOT running. To use it, rename it
; to example.mrc and type /reload. Only files ending in .mrc are loaded.
;
; Lines starting with a semicolon are notes. Everything here is a small
; subset of the mIRC scripting language. Type /help scripts for the list.

; An alias is your own command. Type: /hi bob
alias hi echo Hello $1, welcome to $network

; An alias can give back an answer with return, and be used as $double(5)
alias double return $calc($1 * 2)

; Speak a message out loud when somebody says the word "apple" in a channel
on *:TEXT:*apple*:#:{
  speak $nick mentioned apple in $chan
}

; Greet people who join, but not yourself
on *:JOIN:#:{
  if ($nick != $me) { echo $nick joined $chan on $network }
}

; Answer a simple command. Be careful with auto-replies: other people's
; scripts may reply back to yours, and that can turn into a flood.
on *:TEXT:!time:#:{
  msg $chan The time here is $time
}

; Keep a count between runs. Variables that start with % are remembered.
on *:TEXT:!count:#:{
  inc %count
  msg $chan I have been asked $+ $chr(32) $+ %count times
}

; Ask someone which client they use: type /whatclient bob. Their answer
; comes back as a CTCPREPLY event, where $1 is the request and $2- the answer.
alias whatclient ctcp $1 version
on *:CTCPREPLY:VERSION*:{
  echo $nick uses $2-
}

; A timer: after 10 seconds, speak a reminder, once
alias remind timerremind 1 10 speak Time to check the channel
"""


def make_example_script() -> None:
    """Create the scripts folder, with a sample that is switched off."""
    folder = scripts_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "example.txt"
        if not path.exists():
            path.write_text(EXAMPLE_SCRIPT, encoding="utf-8")
    except OSError:
        pass


class ScriptHost:
    """The only things a script is allowed to do to the client.
    There is deliberately no way to run programs or touch files.

    Everything a script sends goes to one server: the one the event came from,
    or the server you are on if you typed the command yourself."""

    def __init__(self, frame: MainFrame) -> None:
        self.f = frame
        self.current: ServerConnection | None = None  # the server for what is running now, set by the window
        self.sends: list[float] = []
        self.warned = False
        self.refused: set[str] = set()  # scripts you said no to, until the program restarts
        self.asking: set[str] = set()  # scripts being asked about right now
        self.reported: dict[str, float] = {}  # what a report starts with -> when last spoken (9.1)

    def conn(self) -> ServerConnection | None:
        """The server a script is working with right now."""
        return self.current if self.current is not None else self.f.active

    def ready(self) -> ServerConnection | None:
        """The server a script may send to now, or None (after saying why not)."""
        conn = self.conn()
        if conn is None or not conn.connected:
            self.f.add_message("A script tried to send something while you are not connected.", speak=True)
            return None
        # A speed limit, so a script cannot flood the server and get you banned.
        now = time.time()
        self.sends = [t for t in self.sends if now - t < 5]
        if len(self.sends) >= 8:
            if not self.warned:
                self.warned = True
                self.f.add_message("A script is sending too fast. Some messages were not sent.", speak=True)
            return None
        self.warned = False
        self.sends.append(now)
        return conn

    def echo(self, text: str) -> None:
        self.f.add_message(strip_codes(text), speak=True, source=self.current)

    def report(self, text: str) -> None:
        """A script error or note. Errors can repeat what someone typed, so it is cleaned
        and cut short, and each script's errors are spoken at most once in REPORT_GAP
        seconds; the rest are only shown (release 9.1)."""
        text = strip_codes(text)
        if len(text) > MAX_REPORT:
            text = text[: MAX_REPORT - 3].rstrip() + "..."
        key = text.partition(":")[0]
        now = time.monotonic()
        speak = now - self.reported.get(key, -REPORT_GAP) >= REPORT_GAP
        if speak:
            self.reported[key] = now
        self.f.add_message(text, speak=speak)

    def send_message(self, target: str, text: str) -> None:
        conn = self.ready()
        if conn is None:
            return
        text = text[:400]
        conn.send_chat(target, text)
        if target[:1] in ("#", "&"):
            conn.add_message(conn.channel_label(target, "You: " + text))
        else:
            conn.add_message(f"You to {target}: {text}")

    def send_action(self, target: str, text: str) -> None:
        conn = self.ready()
        if conn is None:
            return
        text = text[:400]
        conn.send_chat(target, text, action=True)
        conn.add_message(conn.channel_label(target, f"* {conn.nick} {text}"))

    def send_notice(self, target: str, text: str) -> None:
        conn = self.ready()
        if conn is None:
            return
        text = text[:400]
        conn.send_chat(target, text, kind="NOTICE")
        conn.add_message(f"Notice to {target}: {text}")

    def raw(self, line: str) -> None:
        conn = self.ready()
        if conn is not None:
            conn.send_raw(line)

    def raw_line(self, line: str, script: str) -> None:
        """A line a script sends to the server as it is, with /raw or /quote. Such a
        line can do anything your connection can, so unless you switched it off in
        settings, a script asks you before its first one. Yes is remembered; No
        blocks that script's raw lines until the program restarts."""
        settings = self.f.settings
        key = script.lower()
        if settings.scripts_ask_raw and key not in settings.scripts_raw_allowed:
            if key in self.refused or key in self.asking:
                return  # already said no, or the question is still open
            self.asking.add(key)
            try:
                allowed = self.ask_raw(script, line)
            finally:
                self.asking.discard(key)
            if not allowed:
                self.refused.add(key)
                self.report(
                    f"Blocked {script} from sending lines straight to the server. "
                    "It can ask again after the program restarts."
                )
                return
            if not self.f.set_scripts_raw_allowed((*settings.scripts_raw_allowed, key)):
                self.report("That choice could not be saved, so it lasts until the program closes.")
        self.raw(line)

    def ask_raw(self, script: str, line: str) -> bool:
        """Ask you whether script may send lines straight to the server. True for yes."""
        shown = line if len(line) <= 200 else line[:200] + "..."
        answer = wx.MessageBox(
            f"The script {script} wants to send this line straight to the server:\n\n{shown}\n\n"
            "A line like this can do anything your connection can. "
            f"Allow {script} to send lines like this from now on?\n\n"
            f"Type /scriptraw forget {script} to take this back later.",
            "A script wants to send a raw line",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
            self.f,
        )
        return answer == wx.YES

    def client_command(self, line: str) -> None:
        if self.ready() is None:  # the same speed limit as everything else a script sends
            return
        self.f.commands.handle(line if line.startswith("/") else "/" + line, connection=self.conn())

    def speak(self, text: str) -> None:
        if speech.SPEAKER is not None:
            with contextlib.suppress(Exception):
                speech.say(text, interrupt=False)

    def play(self, name: str) -> None:
        if name in self.f.sound_files:
            self.f.play_sound(name)
            return
        if not name.lower().endswith(".wav"):
            return
        path = scripts_folder() / name  # a full path in name replaces the folder
        if name.startswith(("\\\\", "//")) or str(path).startswith(("\\\\", "//")):
            # A network path, like \\computer\share\x.wav. Even looking at one makes
            # Windows connect to that computer and offer your sign-in details.
            self.report(
                "A script tried to play a sound from another computer. Only sounds on this computer play."
            )
            return
        if path.is_file():
            sounds.play_file(path)

    def my_nick(self) -> str:
        conn = self.conn()
        return conn.nick if conn else ""

    def server_name(self) -> str:
        conn = self.conn()
        return conn.profile.server if conn else ""

    def network_name(self) -> str:
        conn = self.conn()
        return conn.name if conn else ""

    def active_channel(self) -> str:
        conn = self.conn()
        return (conn.channel or "") if conn else ""

    def schedule(self, seconds: float, function: Callable[[], None]) -> wx.CallLater:
        # A timer keeps working with the server it was set up on. It remembers
        # which server, not the connection itself, because /connect makes a new one.
        server_id = self.current.profile.id if self.current is not None else None

        def run() -> None:
            previous = self.current
            self.current = next((c for c in self.f.connections if c.profile.id == server_id), None)
            try:
                function()
            finally:
                self.current = previous

        return wx.CallLater(int(seconds * 1000), run)
