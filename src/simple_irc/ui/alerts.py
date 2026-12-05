"""Windows notifications, the taskbar button and the system tray (release 1.6).
Each is off until you switch it on, in settings on the Notifications tab:

- A Windows notification for a mention or private message when the program is
  not in front. It says who and where, never what was said, unless you choose
  "Show the message in notifications". Choosing it brings the program forward,
  in that conversation. At most one every NOTIFY_GAP seconds: more in that time
  become one, "3 new messages".
- Flashing the taskbar button, for the same.
- Keeping running in the system tray when the window is closed. The tray icon's
  menu has Show and Quit, and Enter on it shows the window. /quit, Exit on the
  File menu, or Quit on the tray menu really closes.

Speech through NVDA is unchanged by all of this."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import wx
import wx.adv

from simple_irc.app_info import TITLE
from simple_irc.network.server_connection import is_direct
from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

log = logging.getLogger(__name__)

NOTIFY_GAP = 5.0  # seconds: at most one notification in this time
SAID_BY = ("Private message from ", "Direct chat from ")  # in front of a private line
EVT_NOTE_CLICK = wx.PyEventBinder(wx.adv.wxEVT_NOTIFICATION_MESSAGE_CLICK)
STILL_RUNNING = (
    "Simple IRC is still running in the system tray. Windows+B goes to the tray; "
    "Enter on its icon brings the window back. /quit closes it."
)


@dataclass
class Alert:
    title: str  # who and where: "Private message from bob"
    body: str  # what was said, if you chose that; otherwise where to go
    server: str  # the server's id, to go there
    place: str | None  # the channel or conversation, to go there


def who_said(text: str) -> tuple[str, str]:
    """The nickname and words in a chat line as shown: "Libera, python, bob: hi"
    gives ("bob", "hi"), and "* bob waves" gives ("bob", "waves"). Server and
    channel names in front are passed over; ("", text) if there is no nickname."""
    while ", " in text:
        first, rest = text.split(", ", 1)
        if ":" in first or " " in first:
            break
        text = rest  # a server or channel name
    for words in SAID_BY:
        if text.startswith(words):
            text = text[len(words) :]
    if text.startswith("* ") and " " in text[2:]:
        nick, words = text[2:].split(" ", 1)
        return nick, words
    nick, colon, words = text.partition(": ")
    if colon and nick and " " not in nick:
        return nick, words
    return "", text


def describe(text: str, place: str | None, server_name: str, several: bool) -> tuple[str, str]:
    """A notification's title and the words said, for a line shown in place."""
    nick, words = who_said(text)
    on = f" on {server_name}" if several else ""
    if place and place[:1] in "#&!+":
        title = f"{nick} mentioned you in {place}{on}" if nick else f"Mention in {place}{on}"
    elif place and is_direct(place):
        title = f"Direct chat from {place[1:]}{on}"
    elif place:
        title = f"Private message from {place}{on}"
    else:
        title = f"New message{on}"
    return title, words


class Tray(wx.adv.TaskBarIcon):
    """The icon in the system tray, while the window may be closed into it."""

    def __init__(self, alerts: Alerts) -> None:
        super().__init__()
        self.alerts = alerts
        self.show_id = wx.NewIdRef()
        self.quit_id = wx.NewIdRef()
        icon = wx.ArtProvider.GetIcon(wx.ART_INFORMATION, wx.ART_OTHER, (16, 16))
        self.SetIcon(icon, TITLE)
        # Enter on the icon (Windows+B, then arrows) is a left click to Windows.
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_UP, lambda event: alerts.bring_back())
        self.Bind(wx.adv.EVT_TASKBAR_LEFT_DCLICK, lambda event: alerts.bring_back())
        self.Bind(wx.EVT_MENU, lambda event: alerts.bring_back(), id=self.show_id)
        self.Bind(wx.EVT_MENU, lambda event: alerts.quit(), id=self.quit_id)

    def CreatePopupMenu(self) -> wx.Menu:  # noqa: N802 (wxPython's name)
        menu = wx.Menu()
        menu.Append(self.show_id, "&Show the window")
        menu.Append(self.quit_id, "&Quit")
        return menu


class Alerts:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.last_shown = 0.0  # when the last notification was shown
        self.waiting: list[Alert] = []  # ones held back by NOTIFY_GAP
        self.timer: wx.CallLater | None = None
        self.notes: list[wx.adv.NotificationMessage] = []  # kept, so a click still arrives
        self.tray: Tray | None = None
        self.quitting = False  # True once you chose to really close

    # ---- a mention or private message arrived -----------------------------------------

    def in_front(self) -> bool:
        return self.frame.IsShown() and self.frame.IsActive()

    def message(self, text: str, source: ServerConnection | None, place: str | None) -> None:
        """Called for each mention and private message, as it is shown."""
        settings = self.frame.settings
        if not (settings.toasts or settings.flash_taskbar) or self.in_front():
            return
        if settings.flash_taskbar and self.frame.IsShown():
            self.frame.RequestUserAttention(wx.USER_ATTENTION_INFO)
        if not settings.toasts or source is None:
            return
        several = len(self.frame.connections) > 1
        title, words = describe(text, place, source.name, several)
        body = words if settings.toast_message else "Choose this to go there."
        self.queue(Alert(title, body, source.profile.id, place))

    def queue(self, alert: Alert) -> None:
        wait = self.last_shown + NOTIFY_GAP - time.time()
        if wait <= 0 and not self.waiting:
            self.show(alert)
            return
        self.waiting.append(alert)
        if self.timer is None:
            self.timer = wx.CallLater(max(int(wait * 1000), 1), self.flush)

    def flush(self) -> None:
        """NOTIFY_GAP has passed: show what waited, as one."""
        self.timer = None
        waiting, self.waiting = self.waiting, []
        if len(waiting) == 1:
            self.show(waiting[0])
        elif waiting:
            newest = waiting[-1]
            body = "The newest: " + newest.title + ". Choose this to go there."
            self.show(Alert(f"{len(waiting)} new messages", body, newest.server, newest.place))

    def show(self, alert: Alert) -> None:
        self.last_shown = time.time()
        try:
            note = wx.adv.NotificationMessage(alert.title, alert.body, self.frame)
            note.Bind(EVT_NOTE_CLICK, lambda event: self.go_to(alert))
            note.Show(wx.adv.NotificationMessage.Timeout_Auto)
        except Exception:
            log.exception("A Windows notification could not be shown")
            return
        self.notes = [*self.notes[-9:], note]

    # ---- coming back ----------------------------------------------------------------

    def bring_back(self) -> None:
        """Show the window and put it in front, with the typing box ready."""
        frame = self.frame
        frame.Show()
        frame.Iconize(False)
        frame.Raise()
        frame.input_box.SetFocus()

    def go_to(self, alert: Alert) -> None:
        """A notification was chosen: come forward, in that conversation."""
        self.bring_back()
        frame = self.frame
        conn = next((c for c in frame.connections if c.profile.id == alert.server), None)
        if conn is None or not alert.place:
            return
        if conn is not frame.active:
            frame.servers.active = conn
        known = {irc_lower(place) for place in (*conn.joined, *conn.queries)}
        if irc_lower(alert.place) in known or is_direct(alert.place):
            conn.switch_to(alert.place)
            frame.buffers.follow()
            frame.review.speak_now("Now talking in " + frame.places.where(conn, alert.place) + ".")

    # ---- the tray, and closing ------------------------------------------------------

    def apply_setting(self) -> None:
        """Keep running in the tray was switched on or off in settings."""
        if self.frame.settings.tray and self.tray is None:
            self.tray = Tray(self)
        elif not self.frame.settings.tray and self.tray is not None:
            self.remove_tray()

    def remove_tray(self) -> None:
        if self.tray is not None:
            self.tray.RemoveIcon()
            self.tray.Destroy()
            self.tray = None

    def closing(self, event: wx.CloseEvent) -> bool:
        """The window is being closed. With the tray on (and not quitting), it is only
        hidden, and this returns True; otherwise it really closes."""
        if self.frame.settings.tray and self.tray is not None and not self.quitting and event.CanVeto():
            event.Veto()
            self.frame.Hide()
            self.frame.review.speak_now(STILL_RUNNING)
            return True
        return False

    def quit(self) -> None:
        """/quit, Exit, or Quit on the tray menu: really close."""
        self.quitting = True
        self.frame.Close()

    def stop(self) -> None:
        if self.timer is not None:
            self.timer.Stop()
            self.timer = None
        self.remove_tray()
