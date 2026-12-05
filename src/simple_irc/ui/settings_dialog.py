"""The settings window. The servers are a list with Add, Edit and Remove
buttons. Then a box for the words that count as mentions, checkboxes, and the
sound pack with the join and leave sounds."""

from dataclasses import replace

import wx

from simple_irc.settings.settings_store import ServerProfile, Settings, clean_mention_words, new_profile_id
from simple_irc.settings.sound_choices import OFF, STANDARD, shown, with_event_sound
from simple_irc.ui import sounds
from simple_irc.ui.server_dialog import ServerDialog


def describe(profile: ServerProfile) -> str:
    """How a server reads in the list."""
    start = "connects at start" if profile.autoconnect else "does not connect at start"
    signs_in = ", signs in" if profile.password or profile.certificate else ""
    return f"{profile.name}: {profile.server} port {profile.port}, nickname {profile.nick}, {start}{signs_in}"


# The IRCv3 choices (capabilities.py): the setting, and its checkbox.
FEATURES = (
    ("chat_history", "When joining a channel, &fetch its recent messages from servers that keep history"),
    ("echo_messages", "Show your messages as the server sends them &back (echo)"),
    ("hear_typing", "&Say when someone is typing to you privately"),
    ("share_typing", "&Let people see when you are typing to them"),
    ("read_markers", "Share where you have &read up to with your other devices (read markers)"),
)


class FeaturesDialog(wx.Dialog):
    """The IRCv3 choices, opened from the settings window. Each works only on
    servers that offer it, and is off until you switch it on."""

    def __init__(self, parent: wx.Window | None, values: dict[str, bool]) -> None:
        super().__init__(parent, title="IRCv3 features")
        sizer = wx.BoxSizer(wx.VERTICAL)
        self.boxes: dict[str, wx.CheckBox] = {}
        for name, label in FEATURES:
            box = wx.CheckBox(self, label=label)
            box.SetValue(values[name])
            self.boxes[name] = box
            sizer.Add(box, 0, wx.LEFT | wx.RIGHT | wx.TOP, 10)
        sizer.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.boxes[FEATURES[0][0]].SetFocus()

    def values(self) -> dict[str, bool]:
        return {name: box.GetValue() for name, box in self.boxes.items()}


class SettingsDialog(wx.Dialog):
    def __init__(self, parent: wx.Window, settings: Settings) -> None:
        super().__init__(parent, title="Settings")

        # A working copy. Nothing changes until you press OK.
        self.original = settings
        self.servers = list(settings.servers)

        # Each label is created just before its box, so screen readers
        # use the label as the box's name. The & sets the Alt key.
        servers_label = wx.StaticText(self, label="&Servers")
        self.server_list = wx.ListBox(self, name="Servers", size=(460, 110))
        self.add_button = wx.Button(self, label="A&dd server...")
        self.edit_button = wx.Button(self, label="&Edit server...")
        self.remove_button = wx.Button(self, label="Re&move server")
        self.server_list.Bind(wx.EVT_LISTBOX, self.on_select)
        self.server_list.Bind(wx.EVT_LISTBOX_DCLICK, self.on_edit)
        self.add_button.Bind(wx.EVT_BUTTON, self.on_add)
        self.edit_button.Bind(wx.EVT_BUTTON, self.on_edit)
        self.remove_button.Bind(wx.EVT_BUTTON, self.on_remove)

        buttons = wx.BoxSizer(wx.HORIZONTAL)
        buttons.Add(self.add_button, 0, wx.RIGHT, 8)
        buttons.Add(self.edit_button, 0, wx.RIGHT, 8)
        buttons.Add(self.remove_button, 0)

        words_label = wx.StaticText(
            self, label="Other words that count as me&ntions, separated by commas (your nickname always does)"
        )
        self.words_box = wx.TextCtrl(
            self, value=", ".join(settings.mention_words), name="Other words that count as mentions"
        )
        self.label_box = wx.CheckBox(self, label="Always show the channel name on e&very message")
        self.review_box = wx.CheckBox(self, label="Enable hidden &review buffer (Ctrl+Up, Ctrl+Down)")
        self.chat_box = wx.CheckBox(
            self,
            label="Ctrl+&Left and Ctrl+Right step through chat only (off keeps word jumping)",
        )
        self.repeat_box = wx.CheckBox(self, label="Enable re&peat shortcuts (Ctrl+1 to 9, Ctrl+0)")

        self.sounds_box = wx.CheckBox(
            self, label="Play s&ounds for messages, mentions, private messages and joins"
        )
        # The sound pack, and the sounds for people joining and leaving (sound_choices.py).
        packs = sounds.pack_names()
        self.pack_values = with_missing(["", *packs], settings.sound_pack)
        pack_label = wx.StaticText(self, label="Sound pa&ck")
        self.pack_choice = wx.Choice(self, choices=[shown(v) for v in self.pack_values], name="Sound pack")
        self.pack_choice.SetSelection(index_of(self.pack_values, settings.sound_pack))
        chosen = dict(settings.event_sounds)
        self.event_choices: dict[str, tuple[wx.Choice, list[str]]] = {}
        event_labels = []
        for event, label in (
            ("join", "Sound when someone &joins"),
            ("leave", "Sound when someone leaves or q&uits"),
        ):
            values = with_missing(["", STANDARD, *packs, OFF], chosen.get(event, ""))
            names = ["Same as the sound pack" if v == "" else shown(v) for v in values]
            event_labels.append(wx.StaticText(self, label=label))
            box = wx.Choice(self, choices=names, name=label.replace("&", ""))
            box.SetSelection(index_of(values, chosen.get(event, "")))
            self.event_choices[event] = (box, values)
            event_labels.append(box)

        self.quiet_box = wx.CheckBox(
            self, label="&Quiet mode: speak only mentions, private messages and important notices"
        )
        self.own_box = wx.CheckBox(self, label="Speak your o&wn messages")
        self.quiet_own_box = wx.CheckBox(self, label="Quiet mode &also silences your own messages")
        self.scripts_box = wx.CheckBox(self, label="Enable mIRC-style e&xtension scripts (.mrc files)")
        self.ctcp_box = wx.CheckBox(
            self, label="&Tell people who ask which client you use, and your time (CTCP replies)"
        )
        self.times_box = wx.CheckBox(self, label="Show the time on each messa&ge")
        self.logs_box = wx.CheckBox(
            self, label="&Keep chat logs: a file for each channel and conversation each day"
        )
        self.raw_box = wx.CheckBox(
            self, label="Scripts must ask before sending lines straight to t&he server (/raw)"
        )
        self.buffers_box = wx.CheckBox(
            self, label="Separate windows (&buffers) for each server, channel and conversation"
        )
        self.shown_only_box = wx.CheckBox(
            self, label="With separate windows, speak onl&y the one you are in, and mentions"
        )
        self.people_box = wx.CheckBox(
            self, label="Show the people &in the channel you are in, beside the messages"
        )
        # IRCv3, on servers that offer it (capabilities.py), in a window of its own.
        self.features = {name: getattr(settings, name) for name, _ in FEATURES}
        self.features_button = wx.Button(self, label="IRCv3 &features...")
        self.features_button.Bind(wx.EVT_BUTTON, self.on_features)
        self.people_box.SetValue(settings.people_list)
        self.buffers_box.SetValue(settings.buffers)
        self.shown_only_box.SetValue(settings.speak_shown_only)
        self.buffers_box.Bind(wx.EVT_CHECKBOX, self.on_buffers_toggle)
        self.raw_box.SetValue(settings.scripts_ask_raw)
        self.times_box.SetValue(settings.show_times)
        self.logs_box.SetValue(settings.chat_logs)
        self.ctcp_box.SetValue(settings.ctcp_replies)
        self.own_box.SetValue(settings.speak_own)
        self.quiet_own_box.SetValue(settings.quiet_own)
        self.scripts_box.SetValue(settings.scripts)
        self.sounds_box.SetValue(settings.sounds)
        self.quiet_box.SetValue(settings.quiet_mode)
        self.label_box.SetValue(settings.always_label)
        self.review_box.SetValue(settings.review_buffer)
        self.chat_box.SetValue(settings.chat_arrows)
        self.repeat_box.SetValue(settings.repeat_shortcuts)
        self.review_box.Bind(wx.EVT_CHECKBOX, self.on_review_toggle)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(servers_label, 0, wx.LEFT | wx.TOP | wx.RIGHT, 10)
        sizer.Add(self.server_list, 0, wx.EXPAND | wx.ALL, 10)
        sizer.Add(buttons, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(words_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.words_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.buffers_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.shown_only_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.people_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.label_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.review_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.chat_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.repeat_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.sounds_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(pack_label, 0, wx.LEFT | wx.RIGHT, 10)
        sizer.Add(self.pack_choice, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        for item in event_labels:
            flags = wx.LEFT | wx.RIGHT | (wx.BOTTOM if isinstance(item, wx.Choice) else 0)
            sizer.Add(item, 0, flags, 10)
        sizer.Add(self.quiet_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.own_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.quiet_own_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.scripts_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.raw_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.ctcp_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.times_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.logs_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.features_button, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizerAndFit(sizer)

        self.on_review_toggle(None)
        self.on_buffers_toggle(None)
        self.refresh_servers(0 if self.servers else None)
        self.server_list.SetFocus()

    def on_features(self, event: wx.CommandEvent) -> None:
        dialog = FeaturesDialog(self, self.features)
        if dialog.ShowModal() == wx.ID_OK:
            self.features = dialog.values()
        dialog.Destroy()
        self.features_button.SetFocus()

    def on_buffers_toggle(self, event: wx.CommandEvent | None) -> None:
        # Hearing only the window you are in needs separate windows.
        self.shown_only_box.Enable(self.buffers_box.GetValue())

    def on_review_toggle(self, event: wx.CommandEvent | None) -> None:
        # The chat-only arrows are part of the review buffer, so they follow it.
        self.chat_box.Enable(self.review_box.GetValue())

    # ---- the list of servers ---------------------------------------------

    def refresh_servers(self, select: int | None = None) -> None:
        self.server_list.Set([describe(p) for p in self.servers])
        if select is not None and self.servers:
            self.server_list.SetSelection(min(select, len(self.servers) - 1))
        self.on_select(None)

    def on_select(self, event: wx.CommandEvent | None) -> None:
        has_choice = self.server_list.GetSelection() != wx.NOT_FOUND
        self.edit_button.Enable(has_choice)
        self.remove_button.Enable(has_choice)

    def names_except(self, index: int) -> list[str]:
        return [p.name for k, p in enumerate(self.servers) if k != index]

    def on_add(self, event: wx.CommandEvent) -> None:
        dialog = ServerDialog(self, None, self.names_except(-1), "Add server")
        if dialog.ShowModal() == wx.ID_OK and dialog.result is not None:
            self.servers.append(replace(dialog.result, id=new_profile_id()))
            self.refresh_servers(len(self.servers) - 1)
        dialog.Destroy()
        self.server_list.SetFocus()

    def on_edit(self, event: wx.CommandEvent) -> None:
        index = self.server_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        dialog = ServerDialog(self, self.servers[index], self.names_except(index), "Edit server")
        if dialog.ShowModal() == wx.ID_OK and dialog.result is not None:
            # the same server, with new details
            self.servers[index] = replace(dialog.result, id=self.servers[index].id)
            self.refresh_servers(index)
        dialog.Destroy()
        self.server_list.SetFocus()

    def on_remove(self, event: wx.CommandEvent) -> None:
        index = self.server_list.GetSelection()
        if index == wx.NOT_FOUND:
            return
        name = self.servers[index].name
        answer = wx.MessageBox(f"Remove {name}?", "Remove server", wx.YES_NO | wx.ICON_QUESTION, self)
        if answer == wx.YES:
            del self.servers[index]
            self.refresh_servers(index)
        self.server_list.SetFocus()

    def event_sounds(self) -> tuple[tuple[str, str], ...]:
        """The join and leave choices, with what the window does not show kept."""
        choices = self.original.event_sounds
        for event, (box, values) in self.event_choices.items():
            choices = with_event_sound(choices, event, values[max(box.GetSelection(), 0)])
        return choices

    def get_settings(self) -> Settings:
        # Start from the settings as they were, so a switch this window does
        # not show is kept, never reset.
        return replace(
            self.original,
            servers=tuple(self.servers),
            always_label=self.label_box.GetValue(),
            sounds=self.sounds_box.GetValue(),
            quiet_mode=self.quiet_box.GetValue(),
            scripts=self.scripts_box.GetValue(),
            review_buffer=self.review_box.GetValue(),
            chat_arrows=self.chat_box.GetValue(),
            repeat_shortcuts=self.repeat_box.GetValue(),
            speak_own=self.own_box.GetValue(),
            quiet_own=self.quiet_own_box.GetValue(),
            ctcp_replies=self.ctcp_box.GetValue(),
            mention_words=clean_mention_words(self.words_box.GetValue()),
            show_times=self.times_box.GetValue(),
            chat_logs=self.logs_box.GetValue(),
            scripts_ask_raw=self.raw_box.GetValue(),
            buffers=self.buffers_box.GetValue(),
            speak_shown_only=self.shown_only_box.GetValue(),
            people_list=self.people_box.GetValue(),
            chat_history=self.features["chat_history"],
            echo_messages=self.features["echo_messages"],
            hear_typing=self.features["hear_typing"],
            share_typing=self.features["share_typing"],
            read_markers=self.features["read_markers"],
            sound_pack=self.pack_values[max(self.pack_choice.GetSelection(), 0)],
            event_sounds=self.event_sounds(),
        )


def with_missing(values: list[str], kept: str) -> list[str]:
    """values, with kept added if it is a pack no longer in the sounds folder, so it is not lost."""
    return values if any(v.casefold() == kept.casefold() for v in values) else [*values, kept]


def index_of(values: list[str], kept: str) -> int:
    return next(i for i, v in enumerate(values) if v.casefold() == kept.casefold())
