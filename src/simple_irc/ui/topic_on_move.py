"""Hearing a channel's topic when you go to it (release 3.39).

If you chose it (Speech tab), moving to a channel you were already in says its
topic once, after what moving says, so you know what is going on there. Joining
a channel says its topic anyway, so that is not said twice. The window checks
where your typing goes each time it is idle, as drafts.py does."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui import speech
from simple_irc.ui.buffers_support import Key

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


class TopicOnMove:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.where: Key | None = None
        self.known: set[Key] = set()  # the channels you were in when last looked

    def on_idle(self, event: wx.IdleEvent) -> None:
        event.Skip()
        self.check()

    def check(self) -> None:
        frame = self.frame
        if not frame.settings.topic_on_move:
            self.where = None
            return
        conn = frame.servers.active
        now = frame.buffers.typing_key()
        before, known = self.where, self.known
        self.where = now
        self.known = {(c.profile.id, irc_lower(name)) for c in frame.connections for name in c.joined}
        if before is None or now == before or now is None or now not in known:
            return  # nothing to say, or a channel just joined, whose topic is said anyway
        if conn is None or not conn.channel:
            return
        topic = conn.channel_settings.topics.get(irc_lower(conn.channel), "")
        said = f"Topic: {topic}" if topic else "No topic."
        if speech.SPEAKER is None:
            return
        try:
            speech.say(frame.spoken(said), interrupt=False, braille=frame.settings.braille)
        except Exception as error:
            frame.append_line("Speech error: " + str(error))
