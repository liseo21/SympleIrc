"""Start the client. From the project folder, run:  python main.py
(or, once installed, python -m simple_irc). SimpleIRC.exe starts here too.

With --check, nothing opens: it only checks that everything the program needs
can be loaded (wxPython, the speech library, secure connections), and exits
with 0 if so. build_exe.py uses it to test the built SimpleIRC.exe."""

import ssl
import sys

import wx

from simple_irc.settings.log import setup_logging
from simple_irc.settings.settings_store import is_first_run
from simple_irc.ui import first_run, speech
from simple_irc.ui.main_window import MainFrame


def self_check() -> int:
    """0 if wxPython, the speech library and secure connections all load; else 1."""
    _app = wx.App()
    if speech.PRISM_CONTEXT is None:
        if sys.stderr:  # None in the windowed exe
            print("The speech library did not load: " + speech.SPEAK_ERROR, file=sys.stderr)
        return 1
    ssl.create_default_context()
    return 0


def main() -> None:
    if "--check" in sys.argv[1:]:
        sys.exit(self_check())
    setup_logging()
    app = wx.App()
    if is_first_run():
        first_run.welcome()  # asks for your nickname, before anything connects
    frame = MainFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
