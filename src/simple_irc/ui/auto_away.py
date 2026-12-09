"""Going away by yourself (release 1.8). In settings, on the Away tab: "Mark me
away after this many minutes without using the computer" (0, the default, is
never) and the away message.

Windows counts any key or mouse use in any program (GetLastInputInfo), not
just this one. Every CHECK_EVERY seconds the program looks: once you have not
used the computer for that long, every connected server is sent the same AWAY
line /away sends. As soon as you use the computer again, you are marked back.

A server you marked away yourself, with /away, is left alone, and auto-away
never marks you back from it. Going away and coming back are shown in the
messages, but not spoken."""

from __future__ import annotations

import ctypes
from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

CHECK_EVERY = 5  # seconds between looks at how long the computer has been unused
BACK_WITHIN = 2 * CHECK_EVERY  # used this recently: you are back
DEFAULT_MESSAGE = "Away from the computer"


class LastInput(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint32)]


def idle_seconds() -> float | None:
    """How long since any key or mouse was used, in any program; None where Windows cannot say."""
    try:
        user32 = ctypes.windll.user32  # pyright: ignore[reportAttributeAccessIssue]
        kernel32 = ctypes.windll.kernel32  # pyright: ignore[reportAttributeAccessIssue]
        info = LastInput(ctypes.sizeof(LastInput), 0)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        now = kernel32.GetTickCount() & 0xFFFFFFFF
    except (AttributeError, OSError):
        return None
    return ((now - info.time) & 0xFFFFFFFF) / 1000


class AutoAway:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.away = False  # marked away by this
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, lambda event: self.check(), self.timer)
        self.timer.Start(CHECK_EVERY * 1000)

    def message(self) -> str:
        return self.frame.settings.away_message or DEFAULT_MESSAGE

    def check(self) -> None:
        """Every CHECK_EVERY seconds: go away, come back, or catch up a server that reconnected."""
        minutes = self.frame.settings.away_minutes
        idle = idle_seconds()
        if idle is None:
            return
        if self.away and (not minutes or idle < BACK_WITHIN):
            self.come_back()
        elif not self.away and minutes and idle >= minutes * 60:
            self.away = True
        if self.away:
            for conn in self.frame.connections:
                self.mark(conn)

    def mark(self, conn: ServerConnection) -> None:
        """Mark one server away, unless it is not connected, or you marked it yourself."""
        if conn.registered and not conn.auto_away and not conn.away_by_hand:
            conn.auto_away = True
            conn.away_reason = self.message()  # for the away reply (release 3.34)
            conn.send_raw("AWAY :" + self.message())

    def come_back(self) -> None:
        self.away = False
        for conn in self.frame.connections:
            if not conn.auto_away:
                continue
            conn.auto_away = False
            if conn.registered and not conn.away_by_hand:
                conn.auto_back = True
                conn.send_raw("AWAY")

    def stop(self) -> None:
        self.timer.Stop()
