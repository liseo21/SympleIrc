"""Asking before closing (release 8.3): with "Ask before closing when something is not sent
yet" ticked on the Window tab, closing the program while there are words in the typing box,
lines kept with Control+Enter, a message waiting to be sent (release 8.0) or a file still
being sent or received asks first."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def unsent(frame: MainFrame) -> list[str]:
    """What closing now would lose, in words."""
    found = []
    if frame.input_box.GetValue().strip():
        found.append("words in the typing box")
    if frame.several.kept:
        found.append("lines kept with Control+Enter")
    if frame.commands.waiting.text:
        found.append("a message waiting to be sent")
    files = sum(conn.dcc.going() for conn in frame.servers.connections)
    if files:
        found.append("a file transfer" if files == 1 else f"{files} file transfers")
    return found


def may_close(frame: MainFrame, event: wx.CloseEvent) -> bool:
    """Whether to go on closing. False means the close was stopped, which it says."""
    if not frame.settings.ask_close or not event.CanVeto():
        return True
    found = unsent(frame)
    if not found:
        return True
    listed = found[0] if len(found) == 1 else ", ".join(found[:-1]) + " and " + found[-1]
    answer = wx.MessageBox(
        f"There is {listed}, not sent yet. Close anyway?",
        "Close Simple IRC",
        wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
        frame,
    )
    if answer == wx.YES:
        return True
    event.Veto()
    frame.alerts.quitting = False
    frame.review.speak_now("Not closed.")
    return False
