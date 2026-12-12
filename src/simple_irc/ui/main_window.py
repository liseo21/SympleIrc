"""The main window. It puts the pieces together: the window itself, showing
messages, the menu, and the settings. The rest of its work is done by helpers,
each in its own file:
  servers_support.py  the servers, and the one you are typing to
  typed_commands.py   what you type, and the commands for the whole program
  review_buffer.py    reviewing and repeating messages
  shortcuts.py        the keyboard shortcuts
  links_support.py    links people have posted
  scripts_support.py  extension scripts
  places_support.py   the names list, and unread messages in other channels
  typing_helpers.py   Up and Down for what you typed before, Tab to finish names
  finding_support.py  searching the messages, when a line arrived, the logs folder
  buffers_support.py  separate windows for each server, channel and conversation
  people_support.py   the people list beside the messages
  notify_support.py   /notify, the friends list
  alerts.py           Windows notifications, the taskbar button and the system tray
  auto_away.py        marking you away when you have not used the computer for a while
  log_reader.py       Control+O: reading and searching the chat logs
  spelling.py         Control+D: the misspelt words in the typing box
  update_check.py     once a day, whether a new version is out"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING

import wx

from simple_irc.app_info import TITLE
from simple_irc.network import dcc
from simple_irc.protocol.irc_protocol import channels_text, irc_lower, parse_channel_keys
from simple_irc.protocol.links import short_links
from simple_irc.settings import say_as
from simple_irc.settings.settings_store import (
    ServerProfile,
    Settings,
    clean_raw_allowed,
    load_settings,
    place_voice,
    read_settings,
    save_settings,
    with_channel_renamed,
    with_notify,
    with_place_speech,
)
from simple_irc.settings.sound_choices import (
    LOUD_EVENTS,
    QUIET_SHARE,
    place_sound,
    volume_of,
    with_place_sound,
)
from simple_irc.ui import (
    channel_settings_window,
    close_check,
    emoji_support,
    quiet_hours,
    sounds,
    speech,
    start_place,
    typed_kept,
    whois_window,
)
from simple_irc.ui.alerts import Alerts
from simple_irc.ui.auto_away import AutoAway
from simple_irc.ui.backup_support import Backups
from simple_irc.ui.breathe import Breathe
from simple_irc.ui.buffers_support import MAX_LINES, Buffers
from simple_irc.ui.buffers_support import TRIM_BY as BUFFER_TRIM
from simple_irc.ui.countdown_moon_morse import Countdown, Morse
from simple_irc.ui.drafts import Drafts
from simple_irc.ui.finding_support import Finding
from simple_irc.ui.formatting import Formatting
from simple_irc.ui.links_support import LinkList
from simple_irc.ui.log_reader import LogReader
from simple_irc.ui.message_choice import MessageChoice
from simple_irc.ui.missed import Missed
from simple_irc.ui.notify_support import NotifySupport
from simple_irc.ui.now_playing import SongWatch
from simple_irc.ui.paste_lines import SeveralLines
from simple_irc.ui.peek import Peek
from simple_irc.ui.people_support import PeopleList
from simple_irc.ui.places_support import Places
from simple_irc.ui.reminders import Reminders
from simple_irc.ui.review_buffer import ReviewBuffer
from simple_irc.ui.saved_window import SavedMessages
from simple_irc.ui.scripts_support import Scripting
from simple_irc.ui.servers_support import ServerList
from simple_irc.ui.settings_dialog import SettingsDialog
from simple_irc.ui.shortcuts import Shortcuts
from simple_irc.ui.sound_support import SoundChoices
from simple_irc.ui.spelling import Spelling
from simple_irc.ui.time_tools import HourChime, Pomodoro
from simple_irc.ui.topic_count_stopwatch import Stopwatch
from simple_irc.ui.topic_on_move import TopicOnMove
from simple_irc.ui.typed_commands import TypedCommands
from simple_irc.ui.typing_helpers import TypingHelpers
from simple_irc.ui.typing_speed_catchup import Catchup
from simple_irc.ui.update_check import UpdateCheck

if TYPE_CHECKING:
    from simple_irc.network.channel_settings import ChannelState
    from simple_irc.network.message_refs import MessageRef
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.network.whois_info import WhoisInfo


MAX_MESSAGES = MAX_LINES  # lines kept in the Messages list, and in each window
TRIM_BY = BUFFER_TRIM  # how many of the oldest go once it is full
MAX_WAITING = 2000  # lines waiting for the window before the network waits for it
MOST_WAIT = 1.0  # seconds the network waits for the window, at most, for each line
TYPING_NAME_GAP = 60  # seconds: "at most once a minute" for the typing click's name (release 9.5)


# "* bob waves", at the start or after where it was: said without the star if you chose (release 3.76).
ACTION_STAR = re.compile(r"(^|, )\* (?=\S)")
# Four or more of one letter or mark, said as two if you chose (release 3.80). Not digits or spaces.
LONG_RUN = re.compile(r"([^\d\s])\1{3,}")
# Two or more words in a row written in capitals, such as I AM SO HAPPY (release 7.9)
CAPITAL_RUN = re.compile(r"\b[A-Z][A-Z']*(?:[ ,.!?]+[A-Z][A-Z']*)+\b")


def calm_capitals(text: str) -> str:
    """Words written in capitals in ordinary letters (release 7.9), so a screen reader does
    not spell short ones out. A single word, such as USB or NASA, is left alone."""

    def calm(match: re.Match[str]) -> str:
        words = match.group(0)
        return words.lower() if sum(c.isalpha() for c in words) >= 4 else words

    return CAPITAL_RUN.sub(calm, text)


class MainFrame(wx.Frame):
    """The Simple IRC Client window."""

    def __init__(self) -> None:
        super().__init__(None, title=TITLE, size=(700, 500))

        self.settings, settings_problem = read_settings()
        self.typing_names_said: dict[str, float] = {}  # person -> when the typing click said them
        self.sound_files = sounds.make_sound_files() if sounds.winsound else {}
        self.servers = ServerList(self)
        self.review = ReviewBuffer(self)
        self.links = LinkList(self)
        self.scripting = Scripting(self)
        self.sound_choices = SoundChoices(self)
        self.commands = TypedCommands(self)
        self.places = Places(self)
        self.typing = TypingHelpers(self)
        typed_kept.load(self)  # what you typed last time, if you chose that (release 8.7)
        self.finding = Finding(self)
        self.buffers = Buffers(self)
        self.people = PeopleList(self)
        self.missed = Missed(self)  # Control+M: mentions and private messages (release 2.5)
        self.several = SeveralLines(self)  # pasting lines, and Control+Enter (release 2.7)
        self.backups = Backups(self)  # /backup and /restore (release 2.10)
        self.formatting = Formatting(self)  # Control+B and Control+G (release 2.12)
        self.notify = NotifySupport(self)  # /notify, the friends list
        self.alerts = Alerts(self)  # notifications, the taskbar button, the tray
        self.auto_away = AutoAway(self)  # marking you away after a while unused
        self.log_reader = LogReader(self)  # Control+O: reading the chat logs
        self.spelling = Spelling(self)  # Control+D: spelling in the typing box
        self.updates = UpdateCheck(self)  # telling you when a new version is out
        self.message_choice = MessageChoice(self)  # replying, reacting, deleting (releases 3.5 to 3.7)
        self.saved = SavedMessages(self)  # Control+F11 and Shift+F11 (release 3.14)
        self.reminders = Reminders(self)  # /remind, /later and /reminders (release 3.23)
        self.drafts = Drafts(self)  # half-typed text kept for each channel (release 3.27)
        self.peek = Peek(self)  # /peek: another channel's last messages (release 3.32)
        self.topic_on_move = TopicOnMove(self)  # a channel's topic on going there (release 3.39)
        self.catchup = Catchup(self)  # what you missed in a channel (release 3.62)
        self.stopwatch = Stopwatch(self)  # release 3.83
        self.sounds_off_until = 0.0  # /soundsoff: no sounds until then (release 3.88)
        self.song_watch = SongWatch(self)  # says a new song, if you chose that (release 4.1)
        self.last_talker: tuple[tuple[str, str], str] | None = None  # release 4.26: window, who
        self.last_place_said: tuple[str, str] | None = None  # release 6.1: the window last spoken
        self.key_help = False  # release 6.9: keys say what they do (/keyhelp), not kept
        self.hour_chime = HourChime(self)  # the time on the hour, if you chose that (release 4.18)
        self.pomodoro = Pomodoro(self)  # /pomodoro (release 4.20)
        self.breathe = Breathe(self)  # /breathe (release 4.21)
        self.countdown = Countdown(self)  # /countdown (release 4.22)
        self.morse = Morse(self)  # /morse (release 4.24)
        self.started = time.time()  # for /uptime (release 3.74)
        self.line_times: list[datetime] = []  # when each line in the message list arrived
        self.line_refs: list[MessageRef | None] = []  # which message each line is (message_refs.py)
        self.waiting_lines = 0  # lines sent to the window that it has not shown yet
        self.waiting_lock = threading.Lock()

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)
        self.sizer = sizer

        # Alt+N jumps to the list of windows, shown only if separate windows are on.
        self.windows_label = wx.StaticText(panel, label="Wi&ndows")
        self.windows_list = wx.ListBox(panel, name="Windows", size=(-1, 90))
        self.windows_list.Bind(wx.EVT_LISTBOX, self.on_window_chosen)
        self.windows_list.Bind(wx.EVT_LISTBOX_DCLICK, lambda event: self.input_box.SetFocus())
        self.windows_list.Bind(wx.EVT_KEY_DOWN, self.on_windows_key)

        # Alt+M jumps to the message list.
        messages_label = wx.StaticText(panel, label="&Messages")
        self.messages = wx.ListBox(panel, name="Messages")
        self.messages.Bind(wx.EVT_CONTEXT_MENU, self.message_choice.on_menu)

        # Alt+P jumps to the people list, shown only if you switched it on.
        self.people_label = wx.StaticText(panel, label="&People: not in a channel")
        self.people_list = wx.ListBox(panel, name="People", size=(200, -1))
        self.people_list.Bind(wx.EVT_KEY_DOWN, self.people.on_key)
        self.people_list.Bind(wx.EVT_LISTBOX_DCLICK, self.people.on_double_click)
        self.people_list.Bind(wx.EVT_CONTEXT_MENU, self.people.on_menu)

        # Alt+T jumps to the typing box.
        input_label = wx.StaticText(panel, label="&Type a message, then press Enter")
        # The box sees Tab itself, to finish names (typing_helpers.py), and moves on when there is none.
        self.input_box = wx.TextCtrl(
            panel, style=wx.TE_PROCESS_ENTER | wx.TE_PROCESS_TAB, name="Type a message"
        )

        sizer.Add(self.windows_label, 0, wx.LEFT | wx.TOP, 8)
        sizer.Add(self.windows_list, 0, wx.EXPAND | wx.ALL, 8)
        # The messages, with the people list to their right.
        row = wx.BoxSizer(wx.HORIZONTAL)
        messages_column = wx.BoxSizer(wx.VERTICAL)
        messages_column.Add(messages_label, 0, wx.LEFT | wx.TOP, 8)
        messages_column.Add(self.messages, 1, wx.EXPAND | wx.ALL, 8)
        self.people_column = wx.BoxSizer(wx.VERTICAL)
        self.people_column.Add(self.people_label, 0, wx.LEFT | wx.TOP, 8)
        self.people_column.Add(self.people_list, 1, wx.EXPAND | wx.ALL, 8)
        row.Add(messages_column, 1, wx.EXPAND)
        row.Add(self.people_column, 0, wx.EXPAND)
        sizer.Add(row, 1, wx.EXPAND)
        sizer.Add(input_label, 0, wx.LEFT, 8)
        sizer.Add(self.input_box, 0, wx.EXPAND | wx.ALL, 8)
        # Speaking new messages (Alt+S) and your own (Alt+W) are in settings, on the
        # Speech tab, and the keys switch them (key_bindings.py).
        panel.SetSizer(sizer)

        self.build_menu()
        self.input_box.Bind(wx.EVT_TEXT_ENTER, self.commands.on_enter)
        self.input_box.Bind(wx.EVT_KEY_DOWN, self.typing.on_key)
        self.input_box.Bind(wx.EVT_TEXT, self.typing.on_text)
        self.input_box.Bind(wx.EVT_TEXT_PASTE, self.several.on_paste)
        self.shortcuts = Shortcuts(self)
        self.Bind(wx.EVT_CHAR_HOOK, self.review.on_key)
        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.Bind(wx.EVT_IDLE, self.drafts.on_idle)
        self.Bind(wx.EVT_IDLE, self.topic_on_move.on_idle)
        self.Bind(wx.EVT_IDLE, self.catchup.on_idle)

        if self.chose_speech(self.settings):
            self.add_message(speech.use(self.settings))  # Speak with (release 2.11)
        if speech.SPEAKER is None:
            self.add_message("Speech is not available: " + speech.SPEAK_ERROR)
        else:
            self.add_message("Speech is ready, using " + str(speech.SPEAKER.name) + ".", speak=True)
            if not self.settings.speak_new:
                self.review.speak_now("New messages are not spoken. Alt+S switches them on.")
        if settings_problem:
            self.add_message(settings_problem, speak=True)
        self.input_box.SetFocus()

        self.scripting.start()
        self.servers.setup()
        self.buffers.apply_setting()
        self.people.apply_setting()
        self.alerts.apply_setting()
        self.tidy_parts()
        self.reminders.load_kept()  # if you chose to keep them (release 3.25)

    def tidy_parts(self) -> None:
        """Delete files that stopped arriving more than a week ago (DCC resuming, dcc.py)."""
        if not self.settings.dcc:
            return
        gone = dcc.tidy_parts(dcc.downloads_folder(self.settings.dcc_folder))
        if gone:
            files = "file" if len(gone) == 1 else "files"
            self.add_message(
                f"Deleted the parts of {len(gone)} {files} that stopped arriving more than "
                f"{dcc.PART_DAYS} days ago: {', '.join(gone)}.",
                speak=True,
            )

    # ---- what connections and scripts use (see Window in server_connection.py) ----

    @property
    def connections(self) -> list[ServerConnection]:
        return self.servers.connections

    @property
    def active(self) -> ServerConnection | None:
        """The server your typing goes to."""
        return self.servers.active

    def add_links(self, urls: list[str], nick: str, where: str, server: str) -> None:
        self.links.add(urls, nick, where, server)

    def fire_script_event(self, event: str, **ctx: str) -> None:
        self.scripting.fire_event(event, **ctx)

    def add_message(
        self,
        text: str,
        speak: bool = False,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
        source: ServerConnection | None = None,
        place: str | None = None,
        when: datetime | None = None,
        hidden: bool = False,
        ref: MessageRef | None = None,
        who: tuple[str, str] | None = None,
    ) -> None:
        """Add a line to the list. Safe to call from any thread.
        source: the server it came from. With more than one server, that server's
        name is put in front, so you can tell them apart.
        speak: also speak it (when speaking is on).
        chat: it is a message from another person, so remember it for repeating.
        mention: it mentions you, or is a private message.
        sound: the name of a sound to play, such as "message" or "join".
        skippable: quiet mode does not speak it (ordinary chat, other people joining).
        place: the channel or conversation it belongs to, for its window (buffers_support.py).
        when: when it was sent, if the server said (IRCv3 server-time); otherwise now.
        hidden: only kept in the review buffer (a join or leave /channelnoise hides).
        ref: which message it is, for replying, reacting and deleting (message_refs.py).
        who: (who sent it, the line without their name or ""), for a chat message."""
        if source is not None and len(self.connections) > 1:
            text = source.name + ", " + text
            if who and who[1]:
                who = (who[0], source.name + ", " + who[1])
        # The time is taken now, as it arrives, not when the window gets round to it.
        when = when or datetime.now()
        if not wx.IsMainThread():
            self.wait_for_window()
        with self.waiting_lock:
            self.waiting_lines += 1
        wx.CallAfter(
            self.show_waiting,
            text,
            speak,
            chat,
            mention,
            sound,
            skippable,
            when,
            source,
            place,
            hidden,
            ref,
            who,
        )

    def wait_for_window(self) -> None:
        """On the network thread: if the window is far behind, as when a server floods
        it, wait a little, so lines are read more slowly instead of piling up."""
        stop = time.monotonic() + MOST_WAIT
        while self.waiting_lines > MAX_WAITING and time.monotonic() < stop:
            time.sleep(0.02)

    def show_waiting(self, *line: object) -> None:
        with self.waiting_lock:
            self.waiting_lines -= 1
        if not self or self.IsBeingDeleted():
            return  # it came just as the window closed: nowhere to show it (release 3.74)
        self.show_message(*line)  # pyright: ignore[reportArgumentType]

    # ---- showing messages ---------------------------------------------------------

    def quiet_now(self) -> bool:
        """Whether it is within the quiet hours you chose with /quiethours (release 3.36)."""
        return bool(self.settings.quiet_hours) and quiet_hours.is_quiet(
            self.settings.quiet_hours, datetime.now()
        )

    def spoken(self, text: str) -> str:
        """How text is said: with web addresses as just their site, if you chose that, and
        words said the way you chose (release 3.22, say_as.py)."""
        text = short_links(text) if self.settings.short_links else text
        if self.settings.actions_without_star:  # release 3.76
            text = ACTION_STAR.sub(r"\1", text)
        if self.settings.short_repeats:  # release 3.80
            text = LONG_RUN.sub(r"\1\1", text)
        if self.settings.emoji_names:  # release 7.4
            text = emoji_support.say_names(text)
        if self.settings.calm_capitals:  # release 7.9
            text = calm_capitals(text)
        return say_as.apply(self.settings.say_as, text)

    def play_sound(self, name: str, source: ServerConnection | None = None, place: str | None = None) -> None:
        """Play the sound for an event, at its pack's volume. place, a channel or conversation
        on source, plays it the way /channelsound chose there: all, quiet, mentions or off.
        name may be several events, such as "reply|message": the first that has a sound
        plays (release 3.9: the reply sound only once you choose one)."""
        if not self.settings.sounds or time.time() < self.sounds_off_until:
            return
        settings = self.settings
        path = None
        for each in name.split("|"):
            path = sounds.choose(each, settings.sound_pack, settings.event_sounds, self.sound_files)
            if path:
                name = each
                break
        mode = place_sound(settings.place_sounds, source.profile.id, place) if source and place else "all"
        if mode == "off" or (mode == "mentions" and name not in LOUD_EVENTS):
            return
        if path:
            percent = volume_of(settings.pack_volumes, sounds.pack_of(path))
            if mode == "quiet":
                percent = max(1, percent * QUIET_SHARE // 100)
            sounds.play_file(sounds.at_volume(path, percent))

    def moved_to(self, conn: ServerConnection, place: str, count: int, mentions: int) -> None:
        """You moved to place, which had count new messages: say so after what moving
        says, such as "Now talking in #python" (release 5.9)."""
        many = f"{count} new message{'s' if count != 1 else ''}"
        named = f", {mentions} mentioning you" if mentions else ""
        wx.CallAfter(self.say_after, f"{many}{named}.")

    def say_after(self, text: str) -> None:
        """Speak text after what is being said now, without cutting it off."""
        if speech.SPEAKER is None:
            return
        try:
            speech.say(text, interrupt=False, braille=self.settings.braille)
        except Exception as error:
            self.append_line("Speech error: " + str(error))

    def spoke(self, conn: ServerConnection, place: str) -> None:
        """You said something in place, by /msg or /me: for Control+F5 and /sincemine (5.1)."""
        self.review.spoke(conn, place)

    def typing_click(self, source: ServerConnection, place: str, nick: str) -> None:
        """Someone started typing in the channel you are in, or to you: a click and their
        name, with "a click and their name" ticked on the Speech tab (release 5.0). Not
        in the message list; quiet mode and quiet hours keep it quiet."""
        if self.settings.quiet_mode or self.quiet_now():
            return
        self.play_sound("typing", source, place)
        if not self.typing_name_due(nick):  # release 9.5
            return
        if self.settings.speak_new and speech.SPEAKER is not None:
            try:
                speech.say(nick, interrupt=False, braille=self.settings.braille)
            except Exception as error:
                self.append_line("Speech error: " + str(error))

    def typing_name_due(self, nick: str) -> bool:
        """Whether the typing click says the name this time: every time, never, or at most
        once a minute for each person, as chosen on the Speech tab (release 9.5)."""
        choice = self.settings.typing_name
        if choice == "never":
            return False
        if choice != "minute":
            return True
        key = nick.split(",")[0].strip().lower()  # "bob, #python" in another channel is bob too
        now = time.monotonic()
        if now - self.typing_names_said.get(key, -TYPING_NAME_GAP) < TYPING_NAME_GAP:
            return False
        self.typing_names_said[key] = now
        if len(self.typing_names_said) > 500:  # forget the oldest
            del self.typing_names_said[next(iter(self.typing_names_said))]
        return True

    def show_message(
        self,
        text: str,
        speak: bool,
        chat: bool = False,
        mention: bool = False,
        sound: str | None = None,
        skippable: bool = False,
        when: datetime | None = None,
        source: ServerConnection | None = None,
        place: str | None = None,
        hidden: bool = False,
        ref: MessageRef | None = None,
        who: tuple[str, str] | None = None,
    ) -> None:
        when = when or datetime.now()
        sender = who[0] if who else ""
        where = (source, place) if source and place else None
        if hidden:
            self.review.record(text, chat, mention, when, sender, where)
            return
        self.buffers.follow()  # first, so a line about where you just went is shown there
        self.people.moved()
        key = self.buffers.key_for(source, place)
        self.append_line(text, when, key, place, chat, mention, ref)
        self.review.record(text, chat, mention, when, sender, where)
        # Say a name only once in a row (release 4.26): the same person, in the same place.
        talker = (key, irc_lower(sender)) if chat and sender else None
        said = text
        if talker and who and who[1] and self.settings.name_once and talker == self.last_talker:
            said = who[1]
        self.last_talker = talker
        # Say a channel's name only when it changes (release 6.1): the list still shows it.
        if chat and source is not None and place and place[:1] in ("#", "&"):
            lead = source.name + ", " if len(self.connections) > 1 else ""
            label = lead + place.lstrip("#&") + ", "
            if self.settings.place_once and key == self.last_place_said and said.startswith(label):
                said = said[len(label) :]
            self.last_place_said = key
        elif not chat or place:
            self.last_place_said = None
        if chat:
            self.peek.record(source, place, text)
        if chat and mention:
            self.alerts.message(text, source, place)
            self.missed.record(text, when, source, place)
        if sound and not (skippable and self.quiet_now()):
            self.play_sound(sound, source, place)
        speak = speak and self.buffers.heard(key, mention)
        if chat and not mention and self.settings.quiet_reading and self.review.reading_back():
            speak = False  # quiet while you read back (release 4.64); mentions are still spoken
        quiet = (self.settings.quiet_mode or self.quiet_now()) and skippable
        if speak and not quiet and speech.SPEAKER is not None and self.settings.speak_new:
            try:
                if chat and self.settings.speak_words:
                    said = say_as.shortened(said, self.settings.speak_words)  # release 3.40
                voice = source.voice_for(place) if source is not None and place else None
                if chat and sender and source is not None:  # a person's own voice first (release 4.94)
                    voice = place_voice(self.settings.person_voices, source.profile.id, sender) or voice
                if voice is not None:
                    speech.say_with(*voice, self.spoken(said))  # its own voice (release 3.29)
                else:
                    speech.say(self.spoken(said), interrupt=False, braille=self.settings.braille)
            except Exception as error:
                self.append_line("Speech error: " + str(error))

    def append_line(
        self,
        text: str,
        when: datetime | None = None,
        key: tuple[str, str] | None = None,
        place: str | None = None,
        chat: bool = False,
        mention: bool = False,
        ref: MessageRef | None = None,
    ) -> None:
        """Add a line to the message list, with its time in front if you chose that
        in settings. Only the list shows the time: it is not spoken. The list is
        only added to, so your reading position never moves. key is the window it
        belongs to (buffers_support.py), or the one you are in if None; it goes in
        the list only if that window is showing."""
        when = when or datetime.now()
        shown = self.with_time(text, when)
        if self.buffers.add(key or self.buffers.shown, place, shown, when, chat, mention, ref):
            self.messages.Append(shown)
            self.line_times.append(when)
            self.line_refs.append(ref)
            self.trim_messages()

    def with_time(self, text: str, when: datetime) -> str:
        return f"{when:%H:%M} {text}" if self.settings.show_times else text

    def replace_message(self, server: str, msgid: str, text: str) -> None:
        """Put text in place of a message wherever it is shown: in the message list
        and in every window. Used when a message is deleted (release 3.6). Safe to
        call from any thread: it waits its turn after the lines before it."""
        wx.CallAfter(self.replace_now, server, msgid, text)

    def replace_now(self, server: str, msgid: str, text: str) -> None:
        if not self or self.IsBeingDeleted():
            return  # the window closed while this waited its turn
        for buffer in [self.buffers.all, *self.buffers.others.values()]:
            buffer.replace(server, msgid, lambda when: self.with_time(text, when))
        for index, ref in enumerate(self.line_refs):
            if ref is not None and ref.server == server and ref.msgid == msgid:
                self.messages.SetString(index, self.with_time(text, self.line_times[index]))
                self.line_refs[index] = None

    def show_people_list(self, on: bool) -> None:
        self.people_column.ShowItems(on)
        self.sizer.Layout()

    def show_windows_list(self, on: bool) -> None:
        self.sizer.Show(self.windows_label, on)
        self.sizer.Show(self.windows_list, on)
        self.sizer.Layout()

    def on_windows_key(self, event: wx.KeyEvent) -> None:
        """Enter in the Windows list goes to the typing box, to talk there."""
        if event.GetKeyCode() in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self.input_box.SetFocus()
        else:
            event.Skip()

    def on_window_chosen(self, event: wx.CommandEvent) -> None:
        index = self.windows_list.GetSelection()
        windows = self.buffers.ordered()
        if 0 <= index < len(windows) and windows[index].key != self.buffers.shown:
            self.buffers.show(windows[index].key)

    def trim_messages(self) -> None:
        """Keep the list from growing for ever. Once it has MAX_MESSAGES lines,
        the oldest TRIM_BY go, all at once, and the line you are on stays chosen."""
        listbox = self.messages
        if listbox.GetCount() <= MAX_MESSAGES:
            return
        chosen = listbox.GetSelection()
        chosen_text = listbox.GetString(chosen) if chosen != wx.NOT_FOUND else None
        listbox.Freeze()
        try:
            for _ in range(TRIM_BY):
                listbox.Delete(0)
        finally:
            listbox.Thaw()
        del self.line_times[:TRIM_BY]
        del self.line_refs[:TRIM_BY]
        if chosen_text is None:
            return
        # Put the choice back on the same line, if it is still there and moved.
        wanted = max(chosen - TRIM_BY, 0)
        if listbox.GetSelection() != wanted or listbox.GetString(wanted) != chosen_text:
            listbox.SetSelection(wanted)

    # ---- the menu and settings ------------------------------------------------------

    def build_menu(self) -> None:
        menu = wx.Menu()
        actions_item = menu.Append(wx.ID_ANY, "Find an &action... (Control+K)")
        missed_item = menu.Append(wx.ID_ANY, "What you &missed... (Control+M)")
        settings_item = menu.Append(wx.ID_ANY, "&Settings...\tCtrl+,")
        register_item = menu.Append(wx.ID_ANY, "&Register your nickname...")
        folder_item = menu.Append(wx.ID_ANY, "Open scri&pts folder")
        logs_item = menu.Append(wx.ID_ANY, "Open chat &logs folder")
        menu.AppendSeparator()
        exit_item = menu.Append(wx.ID_EXIT, "E&xit")
        bar = wx.MenuBar()
        bar.Append(menu, "&File")
        self.SetMenuBar(bar)
        # Like the shortcuts, each menu item runs a slash command (shortcuts.py).
        self.menu_commands = {
            actions_item.GetId(): "/actions",
            missed_item.GetId(): "/missed",
            settings_item.GetId(): "/settings",
            register_item.GetId(): "/register",
            folder_item.GetId(): "/scriptsfolder",
            logs_item.GetId(): "/logs",
            exit_item.GetId(): "/quit",
        }
        for item_id, command in self.menu_commands.items():
            self.Bind(wx.EVT_MENU, lambda event, typed=command: self.commands.handle(typed), id=item_id)

    def set_speak_new(self, on: bool) -> bool:
        """Speak new messages, or not (Alt+S, /speech), and save it. Returns True if saved."""
        self.settings = replace(self.settings, speak_new=on)
        return save_settings(self.settings)

    def set_speak_own(self, on: bool, announce: bool = False) -> None:
        """Speak your own messages, or not, and save the choice. announce says so out loud."""
        self.settings = replace(self.settings, speak_own=on)
        saved = save_settings(self.settings)
        if announce:
            what = "Your own messages will be spoken." if on else "Your own messages will not be spoken."
            self.add_message(what if saved else what + " This could not be saved.", speak=True)
        elif not saved:
            self.add_message("That setting could not be saved.", speak=True)

    def set_ignored(self, nicks: tuple[str, ...]) -> bool:
        """Change the ignore list and save it. Returns True if it was saved."""
        self.settings = replace(self.settings, ignored=nicks)
        return save_settings(self.settings)

    def set_scripts_raw_allowed(self, names: tuple[str, ...]) -> bool:
        """Change which scripts may send raw lines, and save it. Returns True if it was saved."""
        self.settings = replace(self.settings, scripts_raw_allowed=clean_raw_allowed(list(names)))
        return save_settings(self.settings)

    def set_key_bindings(self, bindings: tuple[tuple[str, str], ...]) -> bool:
        """Change your own shortcut keys, make them, and save them. Returns True if saved."""
        self.settings = replace(self.settings, key_bindings=bindings)
        self.shortcuts.build()
        return save_settings(self.settings)

    def set_sound_choices(
        self,
        sound_pack: str | None = None,
        event_sounds: tuple[tuple[str, str], ...] | None = None,
        pack_volumes: tuple[tuple[str, int], ...] | None = None,
    ) -> bool:
        """Change the sound pack, the sound for each event, or a pack's volume, and save it.
        Returns True if saved."""
        if sound_pack is not None:
            self.settings = replace(self.settings, sound_pack=sound_pack)
        if event_sounds is not None:
            self.settings = replace(self.settings, event_sounds=event_sounds)
        if pack_volumes is not None:
            self.settings = replace(self.settings, pack_volumes=pack_volumes)
        return save_settings(self.settings)

    def set_place_sound(self, server: str, place: str, mode: str) -> bool:
        """Choose how sounds play in one channel or conversation, and save it."""
        chosen = with_place_sound(self.settings.place_sounds, server, place, mode)
        self.settings = replace(self.settings, place_sounds=chosen)
        return save_settings(self.settings)

    def set_place_speech(self, server: str, place: str, mode: str) -> bool:
        """Choose what is spoken in one channel or conversation, and save it.
        Returns True if it was saved."""
        speech = with_place_speech(self.settings.place_speech, server, place, mode)
        self.settings = replace(self.settings, place_speech=speech)
        return save_settings(self.settings)

    def change_settings(self, **changes: object) -> bool:
        """Change some settings from a command, and save them. True if they were saved."""
        self.settings = replace(self.settings, **changes)  # pyright: ignore[reportArgumentType]
        return save_settings(self.settings)

    def set_channel_noise(self, server: str, place: str, mode: str) -> bool:
        """Choose which joins, leaves and nickname changes one channel shows (release 2.6),
        and save it. Returns True if it was saved."""
        noise = with_place_speech(self.settings.channel_noise, server, place, mode)
        self.settings = replace(self.settings, channel_noise=noise)
        return save_settings(self.settings)

    def set_notify(self, server: str, nick: str, add: bool) -> bool:
        """Put someone on one server's friends list, or take them off, and save it.
        Returns True if it was saved."""
        friends = with_notify(self.settings.notify_list, server, nick, add)
        self.settings = replace(self.settings, notify_list=friends)
        return save_settings(self.settings)

    def add_server_profile(self, profile: ServerProfile) -> None:
        """Add a server and save it, connecting if it says to: used by /bouncer add
        (release 2.9)."""
        old = self.settings
        self.settings = replace(old, servers=(*old.servers, profile))
        if not save_settings(self.settings):
            self.add_message("The new server could not be saved.", speak=True)
        self.servers.apply_changes(old)

    def set_server_profile(self, profile: ServerProfile) -> bool:
        """Change one server's details (matched by id) and save them, without
        connecting again: used by /register. Returns True if it was saved."""
        servers = tuple(profile if p.id == profile.id else p for p in self.settings.servers)
        self.settings = replace(self.settings, servers=servers)
        for conn in self.connections:
            if conn.profile.id == profile.id:
                conn.profile = profile
        return save_settings(self.settings)

    def away_changed(self, conn: ServerConnection, away: bool) -> None:
        """A server marked you away, or back. Safe to call from any thread."""
        self.missed.away_changed(conn, away)

    def show_channel_settings(self, conn: ServerConnection, state: ChannelState) -> None:
        """A channel's settings are in, for Control+R's window (release 2.8). Safe to call
        from any thread."""
        wx.CallAfter(channel_settings_window.show, self, conn, state)

    def channel_renamed(self, conn: ServerConnection, old: str, new: str) -> None:
        """The server renamed a channel you are in (release 3.13). Safe to call from
        any thread."""
        wx.CallAfter(self.follow_rename, conn, old, new)

    def follow_rename(self, conn: ServerConnection, old: str, new: str) -> None:
        """Give the channel's window, and your saved choices for it, the new name."""
        self.buffers.rename(conn.profile.id, old, new)
        changed = with_channel_renamed(self.settings, conn.profile.id, old, new)
        if changed == self.settings:
            return
        self.settings = changed
        for each in self.connections:
            found = next((p for p in changed.servers if p.id == each.profile.id), None)
            if found is not None:
                each.profile = found
        if save_settings(changed):
            self.add_message(f"Your saved choices for {old} now go with {new}.", speak=True)
        else:
            self.add_message(f"Your choices for {old} now go with {new}, but could not be saved.", speak=True)

    def show_whois(self, conn: ServerConnection, info: WhoisInfo) -> None:
        """A /whois answer for the who-is window has come (release 2.4). Safe to call
        from any thread."""
        wx.CallAfter(whois_window.show, self, conn, info)

    def offer_channel_key(self, conn: ServerConnection, channel: str, key: str) -> None:
        """You joined channel with /join #channel key (release 2.3): ask whether to save
        the password with the server, so the channel is joined with it each time.
        Safe to call from any thread."""
        wx.CallAfter(self.ask_channel_key, conn, channel, key)

    def give_back(self, conn: ServerConnection, channel: str, text: str, reason: str) -> None:
        """A channel refused your message (release 4.59). Safe to call from any thread."""
        wx.CallAfter(self.put_back, conn, channel, text, reason)

    def put_back(self, conn: ServerConnection, channel: str, text: str, reason: str) -> None:
        if conn not in self.connections:
            return
        box = self.input_box
        said = f"{channel} did not take your message: {reason.rstrip('.')}."
        if box.GetValue().strip():
            conn.add_message(said + " Your typing box is not empty, so Up brings it back.", speak=True)
            return
        box.SetValue(text)
        box.SetInsertionPointEnd()
        conn.add_message(said + " It is back in the typing box.", speak=True)

    def ask_channel_key(self, conn: ServerConnection, channel: str, key: str) -> None:
        if conn not in self.connections:
            return
        answer = wx.MessageBox(
            f"Remember the password for {channel} on {conn.name}? "
            "Then it is joined, with its password, each time you connect.",
            "Remember the channel password",
            wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION,
            self,
        )
        if answer != wx.YES:
            return
        profile = conn.profile
        channels = [
            (name, key if irc_lower(name) == irc_lower(channel) else old)
            for name, old in parse_channel_keys(profile.channels)
        ]
        if irc_lower(channel) not in [irc_lower(name) for name, _ in channels]:
            channels.append((channel, key))
        if self.set_server_profile(replace(profile, channels=channels_text(channels))):
            self.add_message(f"Saved {channel} with its password, to join each time you connect.", speak=True)
        else:
            self.add_message("The channel password could not be saved.", speak=True)

    def open_settings(self, event: wx.CommandEvent | None = None) -> None:
        dialog = SettingsDialog(self, self.settings)
        restore = False
        if dialog.ShowModal() == wx.ID_OK:
            old = self.settings
            friends_before = [(conn, conn.notify.names()) for conn in self.connections]
            self.settings = dialog.get_settings()
            saved = save_settings(self.settings)
            if saved:
                self.add_message("Settings saved.", speak=True)
            else:
                self.add_message("Settings applied, but they could not be saved.", speak=True)
            self.use_settings(old, friends_before)
        else:
            restore = dialog.restore_requested  # the Restore button (release 2.10)
        dialog.Destroy()
        self.input_box.SetFocus()
        if restore:
            self.backups.restore()

    @staticmethod
    def chose_speech(settings: Settings) -> bool:
        """Whether speech is set to anything but the way it always was (release 2.11)."""
        return (settings.speak_with, settings.voice_name, settings.voice_rate) != ("auto", "", 50)

    def use_settings(self, old: Settings, friends_before: list) -> None:
        """Make settings just changed take effect."""
        new = self.settings
        if (old.speak_with, old.voice_name) != (new.speak_with, new.voice_name):
            self.add_message(speech.use(new), speak=True)
        elif old.voice_rate != new.voice_rate:
            speech.use(new)  # only the speed (/faster and /slower, release 3.61): said by them
        self.shortcuts.build()
        self.buffers.apply_setting()
        self.people.apply_setting()
        self.alerts.apply_setting()
        self.servers.apply_changes(old)
        self.reminders.setting_changed(old)
        self.song_watch.apply_setting()
        self.hour_chime.apply_setting()
        for conn in self.connections:
            conn.apply_settings()  # IRCv3 abilities that follow your settings
        for conn, before in friends_before:
            if conn in self.connections:
                conn.notify.changed(before)  # the Friends tab
        if old.scripts != self.settings.scripts:
            if self.settings.scripts:
                self.scripting.start()
            else:
                self.scripting.stop()
                self.add_message("Scripts are switched off.", speak=True)

    def settings_restored(self) -> None:
        """A backup was restored (release 2.10): read its settings, and use them."""
        old = self.settings
        friends_before = [(conn, conn.notify.names()) for conn in self.connections]
        self.settings = load_settings()
        self.spelling.own_words = None  # read again when next needed
        self.use_settings(old, friends_before)
        if self.settings.scripts and old.scripts:
            self.scripting.start()  # the backup's scripts; they were stopped before it was written

    def choose_file(self, prompt: str) -> str:
        """Ask which file to send (/dcc send). "" if you changed your mind."""
        with wx.FileDialog(self, prompt, style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as dialog:
            return dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else ""

    def on_close(self, event: wx.CloseEvent) -> None:
        if self.alerts.closing(event):
            return  # only hidden, in the system tray
        if not close_check.may_close(self, event):
            return  # something is not sent yet, and you chose not to close (release 8.3)
        start_place.remember(self)  # where you left off, if you chose that (release 8.5)
        typed_kept.save(self)  # what you typed, if you chose that (release 8.7)
        self.alerts.stop()
        self.auto_away.stop()
        self.updates.stop()
        self.reminders.stop_all()
        for conn in self.servers.connections:
            conn.dcc.close_all()
        self.people.stop()
        self.scripting.stop()
        self.servers.shutdown()
        self.Destroy()
