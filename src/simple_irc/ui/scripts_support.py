"""The client side of scripting: loading scripts, running events, and the
/scripts, /load, /unload and /reload commands."""

from __future__ import annotations

import contextlib
import logging
import os
from collections.abc import Iterator
from typing import TYPE_CHECKING

import wx

from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.scripting.script_host import ScriptHost, make_example_script, scripts_folder
from simple_irc.settings.paths import data_folder

logger = logging.getLogger(__name__)


if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection


def plural(count: int) -> str:
    """The "s" on the end of a word, when there is more than one."""
    return "" if count == 1 else "s"


class ScriptsMixin:
    """Starting and stopping scripts, and passing events to them."""

    def start_scripts(self) -> None:
        """Load every .mrc file from the scripts folder."""
        self.scripts = None
        if not self.settings.scripts:
            return
        make_example_script()
        vars_path = data_folder() / "script_vars.json"
        self.scripts = ScriptEngine(ScriptHost(self), scripts_folder(), vars_path)
        self.report_script_messages(self.scripts.load_all())
        count = len(self.scripts.names())
        if count:
            self.add_message(f"{count} script{plural(count)} loaded.", speak=True)

    def stop_scripts(self) -> None:
        if self.scripts is not None:
            self.scripts.close()
        self.scripts = None

    def report_script_messages(self, messages: list[str]) -> None:
        for message in messages:
            self.add_message("Script: " + message, speak=True)

    @contextlib.contextmanager
    def in_server(self, conn: ServerConnection | None) -> Iterator[None]:
        """While this is open, anything a script sends goes to this server."""
        host = self.scripts.host if self.scripts is not None else None
        previous = host.current if host is not None else None
        if host is not None:
            host.current = conn
        try:
            yield
        finally:
            if host is not None:
                host.current = previous

    def run_script_event(self, event: str, ctx: dict[str, str]) -> bool:
        """Run the scripts for one event. Returns True if a script used halt."""
        engine = self.scripts
        if engine is None:
            return False
        conn = self.connection_named(ctx.get("server")) or self.active
        try:
            with self.in_server(conn):
                return engine.fire(event, ctx)
        except Exception as error:
            logger.error("Script engine problem: %r", error)
            self.add_message("A script caused a problem and was stopped: " + str(error), speak=True)
            return False

    def fire_script_event(self, event: str, **ctx: str) -> None:
        """Called from the network thread. The scripts themselves run on the main thread."""
        if self.scripts is not None:
            wx.CallAfter(self.run_script_event, event, ctx)

    def open_scripts_folder(self, event: wx.CommandEvent | None = None) -> None:
        make_example_script()
        folder = scripts_folder()
        try:
            os.startfile(folder)
        except Exception:
            self.add_message(f"The scripts folder is {folder}", speak=True)

    def script_command(self, command: str, argument: str) -> None:
        engine = self.scripts
        if engine is None:
            self.add_message("Scripts are switched off. Turn them on in settings.", speak=True)
            return
        if command == "scripts":
            names = engine.names()
            if names:
                self.add_message(
                    f"{len(names)} script{plural(len(names))} loaded: {', '.join(names)}. "
                    f"Folder: {scripts_folder()}",
                    speak=True,
                )
            else:
                self.add_message(f"No scripts are loaded. Put .mrc files in {scripts_folder()}", speak=True)
        elif command == "reload":
            self.report_script_messages(engine.reload_all())
            self.add_message(f"{len(engine.names())} script(s) loaded.", speak=True)
        elif command == "load":
            if not argument:
                self.add_message("Usage: /load name", speak=True)
                return
            name = argument if argument.lower().endswith(".mrc") else argument + ".mrc"
            path = scripts_folder() / name  # a full path in name replaces the folder
            loaded, messages = engine.load_file(path)
            self.report_script_messages(messages)
            if loaded:
                self.add_message(f"Loaded {path.name}.", speak=True)
        elif command == "unload":
            if not argument:
                self.add_message("Usage: /unload name", speak=True)
            elif engine.unload(argument):
                self.add_message("Unloaded " + argument + ".", speak=True)
            else:
                self.add_message("No script called " + argument + " is loaded.", speak=True)
