"""The client side of scripting: loading scripts, running events, and the
/scripts, /load, /unload and /reload commands."""

import contextlib
import os

import wx

from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.scripting.script_host import ScriptHost, make_example_script, scripts_folder
from simple_irc.settings.settings_store import log_event, settings_path


class ScriptsMixin:
    """Starting and stopping scripts, and passing events to them."""

    def start_scripts(self):
        """Load every .mrc file from the scripts folder."""
        self.scripts = None
        if not self.settings["scripts"]:
            return
        make_example_script()
        vars_path = os.path.join(os.path.dirname(settings_path()), "script_vars.json")
        self.scripts = ScriptEngine(ScriptHost(self), scripts_folder(), vars_path)
        self.report_script_messages(self.scripts.load_all())
        count = len(self.scripts.names())
        if count:
            self.add_message(
                "%d script%s loaded." % (count, "" if count == 1 else "s"), speak=True
            )

    def stop_scripts(self):
        if self.scripts is not None:
            self.scripts.close()
        self.scripts = None

    def report_script_messages(self, messages):
        for message in messages:
            self.add_message("Script: " + message, speak=True)

    @contextlib.contextmanager
    def in_server(self, conn):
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

    def run_script_event(self, event, ctx):
        """Run the scripts for one event. Returns True if a script used halt."""
        engine = self.scripts
        if engine is None:
            return False
        conn = self.connection_named(ctx.get("server")) or self.active
        try:
            with self.in_server(conn):
                return engine.fire(event, ctx)
        except Exception as error:
            log_event("Script engine problem: " + repr(error))
            self.add_message("A script caused a problem and was stopped: " + str(error), speak=True)
            return False

    def fire_script_event(self, event, **ctx):
        """Called from the network thread. The scripts themselves run on the main thread."""
        if self.scripts is not None:
            wx.CallAfter(self.run_script_event, event, ctx)

    def open_scripts_folder(self, event=None):
        make_example_script()
        folder = scripts_folder()
        try:
            os.startfile(folder)
        except Exception:
            self.add_message("The scripts folder is " + folder, speak=True)

    def script_command(self, command, argument):
        engine = self.scripts
        if engine is None:
            self.add_message("Scripts are switched off. Turn them on in settings.", speak=True)
            return
        if command == "scripts":
            names = engine.names()
            if names:
                self.add_message(
                    "%d script%s loaded: %s. Folder: %s" % (
                        len(names), "" if len(names) == 1 else "s",
                        ", ".join(names), scripts_folder()),
                    speak=True,
                )
            else:
                self.add_message("No scripts are loaded. Put .mrc files in " + scripts_folder(), speak=True)
        elif command == "reload":
            self.report_script_messages(engine.reload_all())
            self.add_message("%d script(s) loaded." % len(engine.names()), speak=True)
        elif command == "load":
            if not argument:
                self.add_message("Usage: /load name", speak=True)
                return
            name = argument if argument.lower().endswith(".mrc") else argument + ".mrc"
            path = name if os.path.isabs(name) else os.path.join(scripts_folder(), name)
            loaded, messages = engine.load_file(path)
            self.report_script_messages(messages)
            if loaded:
                self.add_message("Loaded " + os.path.basename(path) + ".", speak=True)
        elif command == "unload":
            if not argument:
                self.add_message("Usage: /unload name", speak=True)
            elif engine.unload(argument):
                self.add_message("Unloaded " + argument + ".", speak=True)
            else:
                self.add_message("No script called " + argument + " is loaded.", speak=True)
