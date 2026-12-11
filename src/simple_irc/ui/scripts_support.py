"""The client side of scripting: loading scripts, running events, and the
/scripts, /load, /unload and /reload commands."""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Iterator
from pathlib import Path, PureWindowsPath
from typing import TYPE_CHECKING

import wx

from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.scripting.script_host import ScriptHost, make_example_script, scripts_folder
from simple_irc.settings.paths import data_folder, open_folder

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

logger = logging.getLogger(__name__)


def script_path(name: str) -> Path | None:
    """Where /load name is, in the scripts folder, or None if name points anywhere else
    (release 9.1). The name is checked as typed first, so Windows never even looks at a
    network path such as \\\\computer\\share, which would offer it your Windows sign-in."""
    if name.startswith(("\\", "//")) or ":" in name or PureWindowsPath(name).is_absolute():
        return None
    if any(part == ".." for part in PureWindowsPath(name).parts):
        return None
    folder = scripts_folder().resolve()
    path = (folder / name).resolve()
    return path if path.parent == folder or folder in path.parents else None


def plural(count: int) -> str:
    """The "s" on the end of a word, when there is more than one."""
    return "" if count == 1 else "s"


class Scripting:
    """Starting and stopping scripts, and passing events to them."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.engine: ScriptEngine | None = None  # None while scripts are switched off
        self.host: ScriptHost | None = None  # what the engine works through

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def start(self) -> None:
        """Load every .mrc file from the scripts folder."""
        self.engine = None
        self.host = None
        if not self.frame.settings.scripts:
            return
        make_example_script()
        vars_path = data_folder() / "script_vars.json"
        self.host = ScriptHost(self.frame)
        self.engine = ScriptEngine(self.host, scripts_folder(), vars_path)
        self.report(self.engine.load_all())
        count = len(self.engine.names())
        if count:
            self.say(f"{count} script{plural(count)} loaded.")

    def stop(self) -> None:
        if self.engine is not None:
            self.engine.close()
        self.engine = None
        self.host = None

    def report(self, messages: list[str]) -> None:
        for message in messages:
            self.say("Script: " + message)

    def problem(self, error: Exception) -> None:
        logger.error("Script engine problem: %r", error)
        self.say("A script caused a problem and was stopped: " + str(error))

    @contextlib.contextmanager
    def in_server(self, conn: ServerConnection | None) -> Iterator[None]:
        """While this is open, anything a script sends goes to this server."""
        host = self.host
        previous = host.current if host is not None else None
        if host is not None:
            host.current = conn
        try:
            yield
        finally:
            if host is not None:
                host.current = previous

    def run_event(self, event: str, ctx: dict[str, str]) -> bool:
        """Run the scripts for one event. Returns True if a script used halt."""
        engine = self.engine
        if engine is None:
            return False
        servers = self.frame.servers
        conn = servers.named(ctx.get("server")) or servers.active
        try:
            with self.in_server(conn):
                return engine.fire(event, ctx)
        except Exception as error:
            self.problem(error)
            return False

    def fire_event(self, event: str, **ctx: str) -> None:
        """Called from the network thread. The scripts themselves run on the main thread."""
        if self.engine is not None:
            wx.CallAfter(self.run_event, event, ctx)

    def run_alias(self, name: str, argument: str, conn: ServerConnection | None) -> bool:
        """You typed /name for a script alias. Returns False if there is no such alias."""
        engine = self.engine
        if engine is None or not engine.has_alias(name):
            return False
        try:
            with self.in_server(conn):
                engine.run_alias_from_user(name, argument)
        except Exception as error:
            self.problem(error)
        return True

    def open_folder(self, event: wx.CommandEvent | None = None) -> None:
        make_example_script()
        folder = scripts_folder()
        try:
            open_folder(folder)
        except Exception:
            self.say(f"The scripts folder is {folder}")

    def raw_permission(self, argument: str) -> None:
        """/scriptraw lists the scripts you allowed to send raw lines.
        /scriptraw forget name takes that back, so it asks again."""
        allowed = self.frame.settings.scripts_raw_allowed
        word, _, name = argument.strip().partition(" ")
        if not word:
            ask = (
                ""
                if self.frame.settings.scripts_ask_raw
                else " Scripts do not ask at the moment: see settings."
            )
            if allowed:
                self.say(
                    "Scripts allowed to send raw lines: " + ", ".join(allowed) + ". "
                    "Type /scriptraw forget and a name to take it back." + ask
                )
            else:
                self.say("No script has been allowed to send raw lines." + ask)
            return
        name = name.strip().lower()
        if word.lower() != "forget" or not name:
            self.say("Usage: /scriptraw, or /scriptraw forget name")
            return
        key = name if name.endswith(".mrc") else name + ".mrc"
        if self.host is not None:
            self.host.refused.discard(key)  # a no is forgotten too, so it can ask again
        if key not in allowed:
            self.say(f"{key} was not allowed to send raw lines. It will ask if it tries.")
            return
        saved = self.frame.set_scripts_raw_allowed(tuple(n for n in allowed if n != key))
        note = "" if saved else " This could not be saved."
        self.say(f"{key} must ask again before sending raw lines.{note}")

    def command(self, command: str, argument: str) -> None:
        """/scripts, /reload, /load name, /unload name, /timers (off) and /scriptraw."""
        if command == "scriptraw":
            self.raw_permission(argument)
            return
        engine = self.engine
        if engine is None:
            self.say("Scripts are switched off. Turn them on in settings.")
            return
        if command == "scripts":
            names = engine.names()
            if names:
                self.say(
                    f"{len(names)} script{plural(len(names))} loaded: {', '.join(names)}. "
                    f"Folder: {scripts_folder()}"
                )
            else:
                self.say(f"No scripts are loaded. Put .mrc files in {scripts_folder()}")
        elif command == "reload":
            self.report(engine.reload_all())
            self.say(f"{len(engine.names())} script(s) loaded.")
        elif command == "load":
            if not argument:
                self.say("Usage: /load name")
                return
            name = argument if argument.lower().endswith(".mrc") else argument + ".mrc"
            path = script_path(name)  # only in the scripts folder (release 9.1)
            if path is None:
                self.say("Scripts can only be loaded from your scripts folder. Copy the file there first.")
                return
            loaded, messages = engine.load_file(path)
            self.report(messages)
            if loaded:
                self.say(f"Loaded {path.name}.")
        elif command == "timers":
            count = len(engine.timers)
            if argument.strip().lower() == "off":
                for name in list(engine.timers):
                    engine.commands.stop_timer(name)
                self.say(f"Stopped {count} script timer{plural(count)}.")
            else:
                self.say(f"{count} script timer{plural(count)} running. Type /timers off to stop them.")
        elif command == "unload":
            if not argument:
                self.say("Usage: /unload name")
            elif engine.unload(argument):
                self.say("Unloaded " + argument + ".")
            else:
                self.say("No script called " + argument + " is loaded.")
