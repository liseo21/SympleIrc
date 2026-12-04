"""The hidden review buffer and the keyboard shortcuts: Ctrl+1 to 9 and Ctrl+0
repeat recent messages, and Ctrl with the arrow keys steps through history."""

import wx

from simple_irc.ui import speech


class ReviewMixin:
    """Repeating and reviewing messages by keyboard."""

    def apply_settings(self) -> None:
        """Switch the repeat shortcuts on or off to match the settings.
        Switching server with Control+Page Up and Page Down is always on."""
        entries = list(self.server_entries) + list(self.link_entries)
        if self.settings.repeat_shortcuts:
            entries += self.repeat_entries
        self.SetAcceleratorTable(wx.AcceleratorTable(entries))

    def setup_shortcuts(self) -> None:
        entries = []
        for number in range(1, 10):
            item_id = wx.NewIdRef()
            entries.append(wx.AcceleratorEntry(wx.ACCEL_CTRL, ord(str(number)), item_id))
            self.Bind(wx.EVT_MENU, lambda event, n=number: self.repeat_message(n), id=item_id)
        mention_id = wx.NewIdRef()
        entries.append(wx.AcceleratorEntry(wx.ACCEL_CTRL, ord("0"), mention_id))
        self.Bind(wx.EVT_MENU, lambda event: self.repeat_mention(), id=mention_id)
        self.repeat_entries = entries
        self.server_entries = []
        for key, step in ((wx.WXK_PAGEUP, -1), (wx.WXK_PAGEDOWN, 1)):
            item_id = wx.NewIdRef()
            self.server_entries.append(wx.AcceleratorEntry(wx.ACCEL_CTRL, key, item_id))
            self.Bind(wx.EVT_MENU, lambda event, s=step: self.switch_server(s), id=item_id)
        self.link_entries = []
        for key, flags, action in (
            (ord("L"), wx.ACCEL_CTRL, self.show_links),
            (ord("C"), wx.ACCEL_CTRL | wx.ACCEL_SHIFT, self.copy_link),
        ):
            item_id = wx.NewIdRef()
            self.link_entries.append(wx.AcceleratorEntry(flags, key, item_id))
            self.Bind(wx.EVT_MENU, lambda event, a=action: a(), id=item_id)
        self.apply_settings()

    def speak_now(self, text: str) -> None:
        """Speak right away, even if automatic speaking is switched off."""
        if speech.SPEAKER is None:
            self.messages.Append("Speech is not available.")
            return
        try:
            speech.SPEAKER.speak(text, interrupt=True)
        except Exception as error:
            self.messages.Append("Speech error: " + str(error))

    def on_key(self, event: wx.KeyEvent) -> None:
        """Control with an arrow key steps through the hidden review buffer.
        Up and Down step through every line the client printed.
        Left and Right step through just the messages from other people."""
        wanted = (
            self.settings.review_buffer
            and event.ControlDown()
            and not event.AltDown()
            and not event.ShiftDown()
        )
        if wanted:
            code = event.GetKeyCode()
            if code == wx.WXK_UP:
                self.review_step("all", -1)
                return
            if code == wx.WXK_DOWN:
                self.review_step("all", 1)
                return
            if self.settings.chat_arrows:
                if code == wx.WXK_LEFT:
                    self.review_step("chat", -1)
                    return
                if code == wx.WXK_RIGHT:
                    self.review_step("chat", 1)
                    return
        event.Skip()

    def review_step(self, which: str, direction: int) -> None:
        """Move one step older (-1) or newer (+1) and speak that line."""
        if which == "all":
            items = self.all_lines
            position = self.review_pos
        else:
            items = self.history
            position = self.chat_pos

        if not items:
            self.speak_now("Nothing here yet.")
            return

        if position is None or position > len(items):
            position = len(items)
        new_position = position + direction

        if new_position < 0:
            new_position = 0
            self.speak_now("Oldest. " + items[0])
        elif new_position >= len(items):
            new_position = None
            self.speak_now("End of messages.")
        else:
            self.speak_now(items[new_position])

        if which == "all":
            self.review_pos = new_position
        else:
            self.chat_pos = new_position

    def repeat_message(self, number: int) -> None:
        """Control+1 repeats the newest message, Control+2 the one before, and so on."""
        if number <= len(self.history):
            self.speak_now(self.history[-number])
        else:
            self.speak_now("No message there yet.")

    def repeat_mention(self) -> None:
        """Control+0 repeats the last message that mentioned you."""
        if self.mentions:
            self.speak_now(self.mentions[-1])
        else:
            self.speak_now("No mentions yet.")
