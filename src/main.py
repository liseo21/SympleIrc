"""Start the client. Run this file:  python main.py"""

import wx

from main_window import MainFrame

if __name__ == "__main__":
    app = wx.App()
    frame = MainFrame()
    frame.Show()
    app.MainLoop()
