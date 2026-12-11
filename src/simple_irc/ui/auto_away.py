"""Going away by yourself (release 1.8). In settings, on the Away tab: "Mark me
away after this many minutes without using the computer" (0, the default, is
never) and the away message.

Windows counts any key or mouse use in any program (GetLastInputInfo), not
just this one. Every CHECK_EVERY seconds the program looks: once you have not
used the computer for that long, every connected server is sent the same AWAY
line /away sends. As soon as you use the computer again, you are marked back.

With "Mark me away when I lock the computer" ticked on the Away tab (release 8.4), locking
the computer (Windows+L) marks you away at the next look, and unlocking it marks you back.

A server you marked away yourself, with /away, is left alone, and auto-away
never marks you back from it. Going away and coming back are shown in the
messages, but not spoken."""

from __future__ import annotations

import ctypes
import sys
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
        if sys.platform == "darwin":
            quartz = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
            idle = quartz.CGEventSourceSecondsSinceLastEventType
            idle.argtypes = [ctypes.c_int32, ctypes.c_uint32]
            idle.restype = ctypes.c_double
            return float(idle(0, 0xFFFFFFFF))  # combined session, any input event
        user32 = ctypes.windll.user32  # pyright: ignore[reportAttributeAccessIssue]
        kernel32 = ctypes.windll.kernel32  # pyright: ignore[reportAttributeAccessIssue]
        info = LastInput(ctypes.sizeof(LastInput), 0)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        now = kernel32.GetTickCount() & 0xFFFFFFFF
    except (AttributeError, OSError):
        return None
    return ((now - info.time) & 0xFFFFFFFF) / 1000


def computer_locked() -> bool:
    """Whether the computer is locked (release 8.4): the desktop taking the keyboard is not
    your own, or cannot be opened at all. It only looks; it changes nothing."""
    try:
        user32 = ctypes.windll.user32  # pyright: ignore[reportAttributeAccessIssue]
        desk = user32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
        if not desk:
            return True  # the sign-in screen's desktop is not ours to open
        try:
            name = ctypes.create_unicode_buffer(256)
            if not user32.GetUserObjectInformationW(desk, 2, name, ctypes.sizeof(name), None):
                return False
            return name.value.lower() != "default"
        finally:
            user32.CloseDesktop(desk)
    except (AttributeError, OSError):
        return False


class AutoAway:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.away = False  # marked away by this
        self.by_lock = False  # marked away because the computer is locked (release 8.4)
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, lambda event: self.check(), self.timer)
        self.timer.Start(CHECK_EVERY * 1000)

    def message(self) -> str:
        return self.frame.settings.away_message or DEFAULT_MESSAGE

    def check(self) -> None:
        """Every CHECK_EVERY seconds: go away, come back, or catch up a server that reconnected."""
        minutes = self.frame.settings.away_minutes
        locked = self.frame.settings.away_on_lock and computer_locked()
        idle = idle_seconds()
        if locked:
            if not self.away:
                self.away, self.by_lock = True, True
        elif idle is None and not self.by_lock:
            return
        elif self.away and (self.by_lock or not minutes or (idle is not None and idle < BACK_WITHIN)):
            self.come_back()
        elif not self.away and minutes and idle is not None and idle >= minutes * 60:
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
        self.away = self.by_lock = False
        for conn in self.frame.connections:
            if not conn.auto_away:
                continue
            conn.auto_away = False
            if conn.registered and not conn.away_by_hand:
                conn.auto_back = True
                conn.send_raw("AWAY")

    def stop(self) -> None:
        self.timer.Stop()
