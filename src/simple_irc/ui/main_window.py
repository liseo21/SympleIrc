"""The main window. It puts the pieces together: the window itself, showing
messages, the menu, and the settings. The rest of its behaviour comes from the
mixin classes in the other files."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.app_info import TITLE
from simple_irc.settings.settings_store import load_settings, save_settings
from simple_irc.ui import sounds, speech
from simple_irc.ui.links_support import LinksMixin
from simple_irc.ui.review_buffer import ReviewMixin
from simple_irc.ui.scripts_support import ScriptsMixin
from simple_irc.ui.servers_support import ServersMixin
from simple_irc.ui.settings_dialog import SettingsDialog
from simple_irc.ui.sounds import make_sound_files
from simple_irc.ui.typed_commands import TypedCommandsMixin

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection


class MainFrame(ReviewMixin, ServersMixin, LinksMixin, TypedCommandsMixin, ScriptsMixin, wx.Frame):
    """The Simple IRC Client window."""

    def __init__(self) -> None:
        super().__init__(None, title=TITLE, size=(700, 500))

        self.settings = load_settings()
        self.sound_files = make_sound_files() if sounds.winsound else {}
        self.scripts = None  # the script engine, when scripts are switched on
        self.links = []  # links people have posted, newest first
        self.connections = []  # one ServerConnection for each server
        self.active = None  # the server your typing goes to
        self.history = []  # recent chat messages from other people
        self.mentions = []  # messages that mention you, and private messages
        # The hidden review buffer. all_lines holds everything the client prints.
        # review_pos and chat_pos are your reading places. None means "past the
        # newest line", which is where you are until you start stepping back.
        self.all_lines = []
        self.review_pos = None
        self.chat_pos = None

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Alt+M jumps to the message list.
        messages_label = wx.StaticText(panel, label="&Messages")
        self.messages = wx.ListBox(panel, name="Messages")

        # Alt+T jumps to the typing box.
        input_label = wx.StaticText(panel, label="&Type a message, then press Enter")
        self.input_box = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER, name="Type a message")

        sizer.Add(messages_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.messages, 1, wx.EXPAND | wx.ALL, 8)
        sizer.Add(input_label, 0, wx.LEFT, 8)
        sizer.Add(self.input_box, 0, wx.EXPAND | wx.ALL, 8)

        # Alt+S turns automatic speaking on or off.
        self.speak_box = wx.CheckBox(panel, label="&Speak new messages")
        self.speak_box.SetValue(True)
        sizer.Add(self.speak_box, 0, wx.LEFT | wx.BOTTOM, 8)
        panel.SetSizer(sizer)

        self.build_menu()
        self.input_box.Bind(wx.EVT_TEXT_ENTER, self.on_enter)
        self.setup_shortcuts()
        self.Bind(wx.EVT_CHAR_HOOK, self.on_key)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        if speech.SPEAKER is None:
            self.add_message("Speech is not available: " + speech.SPEAK_ERROR)
        else:
            self.add_message("Speech is ready, using " + str(speech.SPEAKER.name) + ".", speak=True)
        self.input_box.SetFocus()

        self.start_scripts()
        self.setup_connections()

    def add_message(
        self,
        text: str,
        speak: bool = False,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
        source: ServerConnection | None = None,
    ) -> None:
        """Add a line to the list. Safe to call from any thread.
        source: the server it came from. With more than one server, that server's
        name is put in front, so you can tell them apart.
        speak: also speak it (when speaking is on).
        chat: it is a message from another person, so remember it for repeating.
        mention: it mentions you, or is a private message.
        sound: the name of a sound to play, such as "message" or "join".
        skippable: quiet mode does not speak it (ordinary chat, other people joining)."""
        if source is not None and len(self.connections) > 1:
            text = source.name + ", " + text
        wx.CallAfter(self.show_message, text, speak, chat, mention, sound, skippable)

    def play_sound(self, name: str) -> None:
        if not self.settings.sounds:
            return
        path = self.sound_files.get(name)
        if path:
            sounds.play_file(path)

    def show_message(
        self,
        text: str,
        speak: bool,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
    ) -> None:
        # The list is only added to. Your reading position never moves.
        self.messages.Append(text)
        self.all_lines.append(text)
        if len(self.all_lines) > 2000:
            self.all_lines.pop(0)
            if self.review_pos is not None:
                self.review_pos = max(0, self.review_pos - 1)
        if chat:
            self.history.append(text)
            if len(self.history) > 200:
                self.history.pop(0)
                if self.chat_pos is not None:
                    self.chat_pos = max(0, self.chat_pos - 1)
        if mention:
            self.mentions.append(text)
            self.mentions = self.mentions[-50:]
        if sound:
            self.play_sound(sound)
        quiet = self.settings.quiet_mode and skippable
        if speak and not quiet and speech.SPEAKER is not None and self.speak_box.GetValue():
            try:
                speech.SPEAKER.speak(text, interrupt=False)
            except Exception as error:
                self.messages.Append("Speech error: " + str(error))

    def build_menu(self) -> None:
        menu = wx.Menu()
        settings_item = menu.Append(wx.ID_ANY, "&Settings...\tCtrl+,")
        folder_item = menu.Append(wx.ID_ANY, "Open scri&pts folder")
        menu.AppendSeparator()
        exit_item = menu.Append(wx.ID_EXIT, "E&xit")
        bar = wx.MenuBar()
        bar.Append(menu, "&File")
        self.SetMenuBar(bar)
        self.Bind(wx.EVT_MENU, self.open_settings, settings_item)
        self.Bind(wx.EVT_MENU, self.open_scripts_folder, folder_item)
        self.Bind(wx.EVT_MENU, lambda event: self.Close(), exit_item)

    def open_settings(self, event: wx.CommandEvent | None = None) -> None:
        dialog = SettingsDialog(self, self.settings)
        if dialog.ShowModal() == wx.ID_OK:
            old = self.settings
            self.settings = dialog.get_settings()
            saved = save_settings(self.settings)
            self.apply_settings()
            if saved:
                self.add_message("Settings saved.", speak=True)
            else:
                self.add_message("Settings applied, but they could not be saved.", speak=True)
            self.apply_server_changes(old)
            if old.scripts != self.settings.scripts:
                if self.settings.scripts:
                    self.start_scripts()
                else:
                    self.stop_scripts()
                    self.add_message("Scripts are switched off.", speak=True)
        dialog.Destroy()
        self.input_box.SetFocus()

    def on_close(self, event: wx.CloseEvent) -> None:
        self.stop_scripts()
        self.shutdown_connections()
        self.Destroy()
