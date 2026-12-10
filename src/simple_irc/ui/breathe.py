"""/breathe, a calm breathing guide (release 4.21).

/breathe        one minute: "Breathe in", "Hold", "Breathe out", 4 seconds each
/breathe 3      three minutes (1 to 10)
/breathe stop   ends it early"""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

STEPS = ("Breathe in.", "Hold.", "Breathe out.")
STEP_SECONDS = 4
USAGE = "Usage: /breathe for one minute, /breathe 3 for three minutes (1 to 10), /breathe stop to end it."


class Breathe:
    """The breathing guide, kept while the program runs."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.timer: wx.CallLater | None = None
        self.left = 0  # steps still to say
        self.said = 0  # steps said so far: in, hold, out, in, ...

    @property
    def running(self) -> bool:
        return self.timer is not None and self.timer.IsRunning()

    def command(self, argument: str) -> None:
        say = self.frame.review.speak_now
        word = argument.strip().lower()
        if word == "stop":
            if self.running:
                self.stop()
                say("Breathing stopped.")
            else:
                say("No breathing guide is running.")
            return
        if word == "":
            minutes = 1
        elif word.isdigit() and 1 <= int(word) <= 10:
            minutes = int(word)
        else:
            say(USAGE)
            return
        self.stop()
        self.left = minutes * 60 // STEP_SECONDS  # 15 a minute, so it ends on a breath out
        self.said = 0
        self.step()

    def stop(self) -> None:
        if self.timer is not None:
            self.timer.Stop()
        self.timer = None
        self.left = 0

    def step(self) -> None:
        """Say the next step, and wait for the one after."""
        self.timer = None
        if not self.frame:  # the window has closed
            return
        say = self.frame.review.speak_now
        if self.left <= 0:
            say("Done. Well breathed.")
            return
        say(STEPS[self.said % len(STEPS)])
        self.said += 1
        self.left -= 1
        self.timer = wx.CallLater(STEP_SECONDS * 1000, self.step)
