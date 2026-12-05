"""The window's keyboard shortcuts.

Control+1 to 9 and Control+0 repeat messages, and can be switched off in settings.
Control+Page Up and Page Down switch server, Control+L lists links and
Control+Shift+C copies the newest link, Control+N lists who is in the channel,
Control+U says what is unread and Control+J goes there, Control+F finds text in the
messages, F3 and Shift+F3 find it again, and Control+T says when a line arrived.
Those are always on. With separate windows on, Control+Tab and Control+Shift+Tab
go to the next and previous window, and Alt+1 to 9 go straight to one. The arrow keys
for the review buffer are handled in review_buffer.py."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


class Shortcuts:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        review = frame.review
        self.repeat_entries = [self.add(wx.ACCEL_CTRL, ord("0"), review.repeat_mention)]
        for number in range(1, 10):
            self.repeat_entries.append(
                self.add(wx.ACCEL_CTRL, ord(str(number)), lambda n=number: review.repeat_message(n))
            )
        self.always_entries = [
            self.add(wx.ACCEL_CTRL, wx.WXK_PAGEUP, lambda: frame.servers.switch(-1)),
            self.add(wx.ACCEL_CTRL, wx.WXK_PAGEDOWN, lambda: frame.servers.switch(1)),
            self.add(wx.ACCEL_CTRL, ord("L"), frame.links.show),
            self.add(wx.ACCEL_CTRL | wx.ACCEL_SHIFT, ord("C"), frame.links.copy),
            self.add(wx.ACCEL_CTRL, ord("N"), frame.places.show_names),
            self.add(wx.ACCEL_CTRL, ord("U"), frame.places.summary),
            self.add(wx.ACCEL_CTRL, ord("J"), frame.places.jump),
            self.add(wx.ACCEL_CTRL, ord("F"), frame.finding.ask),
            self.add(wx.ACCEL_NORMAL, wx.WXK_F3, lambda: frame.finding.next(-1)),
            self.add(wx.ACCEL_SHIFT, wx.WXK_F3, lambda: frame.finding.next(1)),
            self.add(wx.ACCEL_CTRL, ord("T"), frame.finding.say_time),
        ]
        # Separate windows, when they are on (buffers_support.py).
        buffers = frame.buffers
        self.window_entries = [
            self.add(wx.ACCEL_CTRL, wx.WXK_TAB, lambda: buffers.step(1)),
            self.add(wx.ACCEL_CTRL | wx.ACCEL_SHIFT, wx.WXK_TAB, lambda: buffers.step(-1)),
        ]
        for number in range(1, 10):
            self.window_entries.append(
                self.add(wx.ACCEL_ALT, ord(str(number)), lambda n=number: buffers.jump(n))
            )
        self.apply()

    def add(self, flags: int, key: int, action: Callable[[], object]) -> wx.AcceleratorEntry:
        item_id = wx.NewIdRef()
        self.frame.Bind(wx.EVT_MENU, lambda event: action(), id=item_id)
        return wx.AcceleratorEntry(flags, key, item_id)

    def apply(self) -> None:
        """Switch the repeat and window shortcuts on or off to match the settings."""
        entries = list(self.always_entries)
        if self.frame.settings.repeat_shortcuts:
            entries += self.repeat_entries
        if self.frame.settings.buffers:
            entries += self.window_entries
        self.frame.SetAcceleratorTable(wx.AcceleratorTable(entries))
