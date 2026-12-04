"""Start the client. From the project folder, run:  python main.py
(or, once installed, python -m simple_irc)."""

import wx

from simple_irc.settings.log import setup_logging
from simple_irc.ui.main_window import MainFrame


def main() -> None:
    setup_logging()
    app = wx.App()
    frame = MainFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
