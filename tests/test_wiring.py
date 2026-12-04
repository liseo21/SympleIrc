"""Checks that the program's pieces are joined up: every module loads, every
table points at real code, the stand-ins (protocols) match the real classes,
and every command in /help reaches something. No window opens."""

import importlib
import inspect
import pkgutil
import re
import tomllib
import unittest
from unittest import mock

import support
from support import make_connection

import simple_irc
from simple_irc.network.connection_commands import CONNECTION_COMMANDS, ConnectionCommands
from simple_irc.network.irc_events import EventHandler
from simple_irc.network.server_connection import Window
from simple_irc.scripting import mirc_functions
from simple_irc.scripting.mirc_commands import ScriptCommands
from simple_irc.scripting.mirc_common import Host, TimerHandle
from simple_irc.scripting.mirc_functions import FUNCTIONS
from simple_irc.scripting.script_host import ScriptHost
from simple_irc.ui import typed_commands
from simple_irc.ui.typed_commands import HELP, TypedCommands


def parameters(function):
    return [name for name in inspect.signature(function).parameters if name != "self"]


def protocol_members(protocol):
    return [name for name in vars(protocol) if not name.startswith("_")]


class ModuleTests(unittest.TestCase):
    def test_every_module_loads(self):
        names = [info.name for info in pkgutil.walk_packages(simple_irc.__path__, "simple_irc.")]
        self.assertGreater(len(names), 25)
        for name in names:
            with self.subTest(name):
                importlib.import_module(name)

    def test_entry_points_lead_to_main(self):
        # pyproject.toml's installed command, python -m simple_irc, and main.py.
        project = tomllib.loads((support.ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        target = project["project"]["gui-scripts"]["simple-irc"]
        module_name, _, function_name = target.partition(":")
        main = getattr(importlib.import_module(module_name), function_name)
        self.assertTrue(callable(main))
        self.assertEqual(module_name, "simple_irc.__main__")
        main_py = (support.ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("from simple_irc.__main__ import main", main_py)


class ProtocolTests(unittest.TestCase):
    """Each Protocol describes what one part needs from another. The real class
    must have every member, with the same parameters."""

    def assert_matches(self, protocol, real, set_in_init=()):
        for name in protocol_members(protocol):
            with self.subTest(f"{real.__name__}.{name}"):
                if name in set_in_init:
                    self.assertRegex(inspect.getsource(real.__init__), rf"self\.{name}\b")
                    continue
                wanted = vars(protocol)[name]
                real_member = inspect.getattr_static(real, name, None)
                self.assertIsNotNone(real_member, f"{real.__name__} has no {name}")
                if callable(wanted) and not isinstance(wanted, property):
                    self.assertEqual(parameters(real_member), parameters(wanted))

    def test_script_host_is_a_host(self):
        self.assert_matches(Host, ScriptHost)

    def test_main_window_is_a_window(self):
        from simple_irc.ui.main_window import MainFrame

        self.assert_matches(Window, MainFrame, set_in_init=("settings",))

    def test_wx_timer_is_a_timer_handle(self):
        import wx

        self.assert_matches(TimerHandle, wx.CallLater)


class TableTests(unittest.TestCase):
    def test_server_commands_each_have_a_handler(self):
        table = ConnectionCommands(make_connection()).table
        self.assertEqual(sorted(table), sorted(CONNECTION_COMMANDS))
        for name, handler in table.items():
            self.assertEqual(handler.__name__, name)

    def test_every_server_event_handler_is_listed(self):
        handler = EventHandler(make_connection())
        listed = {method.__name__ for method in handler.table.values()}
        defined = {name for name in vars(EventHandler) if name.startswith("on_")}
        # on_server_error is the fallback for error numbers not in the table.
        self.assertEqual(defined - listed, {"on_server_error"})

    def test_every_script_function_is_listed(self):
        defined = {name[3:] for name in vars(mirc_functions) if name.startswith("fn_")}
        self.assertEqual(set(FUNCTIONS), defined)
        for name, function in FUNCTIONS.items():
            self.assertEqual(function.__name__, "fn_" + name)

    def test_every_script_command_is_listed(self):
        engine = mock.Mock()
        table = ScriptCommands(engine).table
        defined = {name[4:] for name in dir(ScriptCommands) if name.startswith("cmd_")}
        # timer and timers are handled before the table, because of /timerNAME.
        self.assertEqual(set(table), defined - {"timer", "timers"})
        self.assertIn("quote", table)


class HelpTests(unittest.TestCase):
    """What /help tells you about must be what the program does."""

    def handled_commands(self):
        source = inspect.getsource(TypedCommands.handle)
        names = set(re.findall(r'command == "(\w+)"', source))
        for group in re.findall(r"command in \(([^)]*)\)", source):
            names |= set(re.findall(r'"(\w+)"', group))
        return names | set(CONNECTION_COMMANDS)

    def test_every_command_in_help_is_handled(self):
        mentioned = set(re.findall(r"/(\w+)", HELP)) | {
            word.lower() for word in re.findall(r"[Ss]lash (\w+)", HELP)
        }
        self.assertGreater(len(mentioned), 15)
        unknown = mentioned - self.handled_commands()
        self.assertEqual(unknown, set(), "help mentions commands nothing handles")

    def test_every_command_is_in_help(self):
        missing = {name for name in self.handled_commands() if not re.search(rf"\b{name}\b", HELP)}
        self.assertEqual(missing, set(), "commands that /help never mentions")

    def test_help_is_what_slash_help_says(self):
        frame = mock.Mock()
        TypedCommands(frame).handle("/help")
        frame.add_message.assert_called_once_with(typed_commands.HELP, speak=True)


class SettingsWindowTests(unittest.TestCase):
    """The settings window must hand back every setting, including ones it
    does not show, so pressing OK never resets a switch. No window is shown."""

    @classmethod
    def setUpClass(cls):
        import wx

        cls.app = wx.GetApp() or wx.App()

    def test_ok_keeps_every_setting(self):
        from dataclasses import fields, replace

        from simple_irc.settings.settings_store import DEFAULT_SETTINGS
        from simple_irc.ui.settings_dialog import SettingsDialog

        # Every switch the other way from its default.
        flipped: dict[str, object] = {
            f.name: not getattr(DEFAULT_SETTINGS, f.name)
            for f in fields(DEFAULT_SETTINGS)
            if isinstance(getattr(DEFAULT_SETTINGS, f.name), bool)
        }
        flipped["ignored"] = ("bob", "eve")
        settings = replace(DEFAULT_SETTINGS, **flipped)
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        try:
            self.assertEqual(dialog.get_settings(), settings)
        finally:
            dialog.Destroy()


if __name__ == "__main__":
    unittest.main()
