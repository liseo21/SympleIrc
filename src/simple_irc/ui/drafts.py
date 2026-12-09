"""Half-typed text kept for each channel (release 3.27).

If you chose it (Window tab), what is in the typing box when you move to
another channel, conversation or server stays with the place you left, and
comes back when you return. Each new place starts with an empty box, or with
what you left there. Kept only while the program runs.

The window checks where your typing goes each time it is idle, so every way of
moving (keys, the windows list, /join, going to a mention) is covered."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.ui.buffers_support import Key

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_DRAFTS = 200


class Drafts:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.where: Key | None = None  # where your typing went when last looked
        self.texts: dict[Key, str] = {}

    def on_idle(self, event: wx.IdleEvent) -> None:
        event.Skip()
        self.check()

    def check(self) -> None:
        """If your typing goes somewhere else now, swap what is in the typing box."""
        frame = self.frame
        if not frame.settings.keep_drafts:
            self.where = None
            self.texts.clear()
            return
        now = frame.buffers.typing_key()
        if self.where is None:
            self.where = now
            return
        if now == self.where:
            return
        box = frame.input_box
        left = box.GetValue()
        if left.strip():
            self.texts[self.where] = left
            while len(self.texts) > MAX_DRAFTS:
                del self.texts[next(iter(self.texts))]
        else:
            self.texts.pop(self.where, None)
        self.where = now
        back = self.texts.pop(now, "") if now is not None else ""
        if back or left:
            box.ChangeValue(back)  # not as typing: nothing is sent, such as "typing" notices
            box.SetInsertionPointEnd()
