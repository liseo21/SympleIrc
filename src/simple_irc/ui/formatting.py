"""Writing bold and colours (release 2.12): Control+B, or /bold, and Control+G,
or /colour.

Control+B puts IRC's bold mark where you are typing, and says "Bold on" or
"Bold off". Control+G opens a short list of the 16 colours everyone's IRC
program agrees on, with "End the colour" first; /colour red does the same
without the list. Each is said as it goes in. Other people see the
formatting; screen readers in this program leave it out unless you choose
to hear it (Speech tab)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import COLOUR_NAMES

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

BOLD = "\x02"
COLOUR = "\x03"
PLAIN = "\x0f"
END_COLOUR = "End the colour"


class Formatting:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.review.speak_now(text)

    def insert(self, code: str) -> None:
        box = self.frame.input_box
        box.WriteText(code)
        box.SetFocus()

    def bold_is_on(self) -> bool:
        """Whether the text just before where you are typing is bold."""
        box = self.frame.input_box
        before = box.GetValue()[: box.GetInsertionPoint()]
        return before[before.rfind(PLAIN) + 1 :].count(BOLD) % 2 == 1

    def bold(self) -> None:
        """Control+B, or /bold: bold starts here, or ends."""
        on = not self.bold_is_on()
        self.insert(BOLD)
        self.say("Bold on." if on else "Bold off.")

    def colour(self, argument: str) -> None:
        """Control+G, or /colour [name]: a colour starts here, or ends."""
        wanted = argument.strip().lower()
        if not wanted:
            wanted = self.choose()
            if not wanted:
                return
        if wanted in ("off", "end", "none", END_COLOUR.lower()):
            self.insert(COLOUR)
            self.say("Colour ends.")
            return
        names = [name.lower() for name in COLOUR_NAMES]
        if wanted not in names:
            self.say("Choose a colour: " + ", ".join(COLOUR_NAMES) + ", or off.")
            return
        # Always two digits, so a number you type next is not read as part of it.
        self.insert(f"{COLOUR}{names.index(wanted):02d}")
        self.say(f"{COLOUR_NAMES[names.index(wanted)].capitalize()} starts.")

    def choose(self) -> str:
        """The list of colours. "" if you changed your mind."""
        choices = [END_COLOUR, *COLOUR_NAMES]
        dialog = wx.SingleChoiceDialog(
            self.frame, "Choose a colour for what you type next.", "Colour", choices
        )
        try:
            return choices[dialog.GetSelection()].lower() if dialog.ShowModal() == wx.ID_OK else ""
        finally:
            dialog.Destroy()
            self.frame.input_box.SetFocus()
