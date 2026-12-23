# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""Start the client with python main.py from the project folder.
The standalone Windows and Mac builds use this entry point too.

With --check, nothing opens: it only checks that everything the program needs
can be loaded (wxPython, the speech library, secure connections), and exits
with 0 if so. build_exe.py uses it to test the built SimpleIRC.exe."""

import os
import sys
from collections.abc import MutableMapping

import wx

from simple_irc.network import certificate_maker
from simple_irc.network.tls import client_context
from simple_irc.settings import linux_keyring
from simple_irc.settings.log import setup_logging
from simple_irc.settings.paths import keep_to_yourself
from simple_irc.settings.settings_store import is_first_run
from simple_irc.ui import first_run, speech
from simple_irc.ui.main_window import MainFrame


def speech_loads() -> bool:
    """Whether the speech library loads, for --check. On Windows it need not find anything to
    speak with: GitHub's computers, where releases are built, have no screen reader and may have
    no voice. Then the library must still load, and know every screen reader and kind of voice in
    settings, NVDA included."""
    speech.initialise()
    if speech.PRISM_CONTEXT is not None:
        return True
    problem = speech.SPEAK_ERROR
    if sys.platform == "win32":
        try:
            import prism

            context = prism.Context()
            for _key, _label, name in speech.WINDOWS_CHOICES:
                if name is not None:
                    context.id_of(name)
        except Exception as error:
            problem += f"; {error!r}"
        else:
            say("The speech library loaded, but found nothing here to speak with: " + problem)
            return True
    say("The speech library did not load: " + problem)
    return False


def say(text: str) -> None:
    if sys.stderr:  # None in the windowed exe, unless main.py gave it the build's report
        print(text, file=sys.stderr, flush=True)


def self_check() -> int:
    """0 if wxPython, the speech library, secure connections and the cryptography
    package (certificates since release 9.68, Linux passwords since 9.69) all load; else 1.
    The proxy package, python-socks, loads with the settings above (release 9.70)."""
    _app = wx.App()
    if not speech_loads():
        return 1
    client_context()
    certificate_maker.make_certificate("check", certificate_maker.new_key(1024))
    key = bytes(linux_keyring.KEY_SIZE)
    if linux_keyring.open_sealed(linux_keyring.seal(b"check", key), key) != b"check":
        say("The cryptography package did not open what it had locked.")
        return 1
    return 0


def give_back_library_path(environment: MutableMapping[str, str] = os.environ) -> None:
    """The built Linux program (release 9.51) starts with LD_LIBRARY_PATH pointing at its
    own libraries. Programs it starts, such as the web browser, xdg-open or paplay, must
    use the computer's own, so the path it was started with is put back. The program
    itself already has its libraries loaded, or finds them beside it."""
    if sys.platform != "linux" or not getattr(sys, "frozen", False):
        return
    before = environment.pop("LD_LIBRARY_PATH_ORIG", None)
    if before:
        environment["LD_LIBRARY_PATH"] = before
    else:
        environment.pop("LD_LIBRARY_PATH", None)


class SimpleIRCApp(wx.App):
    def MacReopenApp(self) -> None:  # noqa: N802 (wxPython's name)
        frame = self.GetTopWindow()
        if isinstance(frame, MainFrame):
            frame.alerts.bring_back()


def main() -> None:
    give_back_library_path()
    if "--check" in sys.argv[1:]:
        sys.exit(self_check())
    keep_to_yourself()  # before anything is written there
    setup_logging()
    app = SimpleIRCApp()
    if sys.platform == "linux":
        from simple_irc.ui import linux_accessibility

        linux_accessibility.start(app)  # GTK/AT-SPI names for Linux screen readers
    if sys.platform != "darwin":
        speech.initialise()
    if is_first_run():
        first_run.welcome()  # asks for your nickname, before anything connects
    frame = MainFrame()
    app.SetTopWindow(frame)
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
