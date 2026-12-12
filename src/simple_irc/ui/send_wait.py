"""Taking back a message (release 8.0): with "Wait before sending a message" ticked
on the Keys tab, Enter waits before sending what you typed, and Escape, or /takeback, puts it
back in the typing box instead."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.typed_commands import TypedCommands

from simple_irc.settings.settings_store import MAX_SEND_WAIT, MIN_SEND_WAIT


class SendWait:
    """The one message waiting to be sent, if any."""

    def __init__(self, commands: TypedCommands) -> None:
        self.commands = commands
        self.text = ""
        self.place: tuple[ServerConnection | None, str] = (None, "")
        self.timer: wx.CallLater | None = None

    def here(self) -> tuple[ServerConnection | None, str]:
        conn = self.commands.frame.servers.active
        return conn, (conn.channel or "") if conn is not None else ""

    def wait(self, text: str) -> None:
        """Keep text to send in 3 seconds. One already waiting is sent now."""
        self.send_now()
        self.text = text
        self.place = self.here()
        self.timer = wx.CallLater(self.commands.frame.settings.send_wait * 1000, self.send_now)
        self.commands.frame.review.speak_now("Sending. Escape takes it back.")

    def stop(self) -> str:
        """Forget the waiting message and give its text."""
        if self.timer is not None:
            self.timer.Stop()
            self.timer = None
        text, self.text = self.text, ""
        return text

    def send_now(self) -> None:
        """Send the waiting message, if any, to where it was typed."""
        text = self.stop()
        if not text:
            return
        if self.here() != self.place:
            self.put_back(text, "Not sent, because you moved to another place.")
            return
        self.commands.send_text(text)

    def put_back(self, text: str, why: str) -> None:
        box = self.commands.frame.input_box
        say = self.commands.frame.review.speak_now
        if box.GetValue().strip():
            say(f"{why} It was: {text}")
            return
        box.SetValue(text)
        box.SetInsertionPointEnd()
        say(f"{why} It is back in the typing box.")

    def set_wait(self, argument: str) -> None:
        """/sendwait says how long a message waits; /sendwait 5 makes it 5 seconds (release 8.6)."""
        frame = self.commands.frame
        say = frame.review.speak_now
        words = argument.split()
        on = (
            ""
            if frame.settings.wait_to_send
            else ' Tick "Wait before sending a message" on the Keys tab to use it.'
        )
        if not words:
            say(f"Messages wait {frame.settings.send_wait} seconds before they are sent.{on}")
            return
        word = words[0].lower().removesuffix("s")
        if not word.isdigit() or not MIN_SEND_WAIT <= int(word) <= MAX_SEND_WAIT:
            say(
                f"Usage: /sendwait and a number of seconds from {MIN_SEND_WAIT} to {MAX_SEND_WAIT}, "
                "such as /sendwait 5."
            )
            return
        seconds = int(word)
        saved = frame.change_settings(send_wait=seconds)
        told = f"Messages now wait {seconds} second{'' if seconds == 1 else 's'} before they are sent.{on}"
        say(told if saved else told + " This could not be saved.")

    def take_back(self, asked: bool = False) -> bool:
        """Escape or /takeback: put the waiting message back in the typing box. Whether there
        was one; asked says that there is none, for /takeback."""
        text = self.stop()
        if text:
            self.put_back(text, "Taken back.")
        elif asked:
            self.commands.frame.review.speak_now(
                'Nothing is waiting to be sent. Tick "Wait before sending a message" '
                "on the Keys tab to be able to take messages back."
            )
        return bool(text)
