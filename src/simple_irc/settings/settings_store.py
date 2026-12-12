"""Your settings: what they hold, their defaults, and loading and saving them.

Settings are kept as settings.json in the SimpleIRC folder. The file looks the
same as it did before these were data classes, so settings from any earlier
version still load.

Server passwords are locked by Windows before they are saved (see secret.py),
as "password_locked". A plain "password" from an earlier version still loads,
and is locked the next time the settings are saved.

Release 3.3: with "Lock commands sent after connecting, and channel passwords"
ticked (lock_more, off at first), those are locked too. A server's commands are
saved as "connect_commands_locked", leaving "connect_commands" blank, and its
channels, if any has a password, as "channels_locked", leaving the channel names
without passwords in "channels". Whichever is locked is read first."""

import json
import re
import shutil
import uuid
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from simple_irc.network import client_certificate, proxy
from simple_irc.protocol.irc_protocol import channels_text, irc_lower, nick_problem, parse_channel_keys
from simple_irc.settings import say_as, secret
from simple_irc.settings.dcc_choices import clean_address, clean_folder, clean_ports
from simple_irc.settings.key_bindings import clean_bindings
from simple_irc.settings.paths import data_folder, write_safely
from simple_irc.settings.sound_choices import (
    clean_event_sounds,
    clean_pack,
    clean_pack_volumes,
    clean_place_sounds,
)


@dataclass(frozen=True)
class ServerProfile:
    """One server you can connect to. The defaults are the server used the
    first time the program runs. Frozen: a change makes a new profile, with
    dataclasses.replace(profile, nick="Pear")."""

    name: str = "Libera"  # what it is called when you hear it, and in /server
    server: str = "irc.libera.chat"  # the address
    port: int = 6697
    nick: str = "Apple"
    # Channels to join, separated by commas; one with a password is written "#secret password".
    channels: str = "##apple-test"
    autoconnect: bool = True  # connect when the program starts
    account: str = ""  # login name for signing in (blank means use the nickname)
    password: str = field(default="", repr=False)  # blank means do not sign in. Never shown.
    # Your certificate file, for signing in without a password (client_certificate.py).
    certificate: str = ""
    proxy: str = ""  # blank for none, "tor", or socks5://host:port or http://host:port (proxy.py)
    id: str = ""  # stays the same when the server is renamed, so changes can be matched up
    # Release 2.3:
    alt_nicks: str = ""  # second-choice nicknames, separated by commas, tried in turn if yours is taken
    regain: bool = False  # with a password: ask NickServ for your nickname back if someone has it
    connect_commands: str = ""  # lines such as /msg ChanServ invite #private, sent after connecting
    # Release 2.9: the network on a soju bouncer this server binds to (bouncer.py), or blank.
    bouncer_network: str = ""
    # Release 3.2, both off at first: prove the password instead of sending it (scram.py),
    # and accept a server's own certificate, remembered the first time (known_certificates.py).
    scram: bool = False
    trust_own_certificate: bool = False


@dataclass(frozen=True)
class Settings:
    """All your settings: the servers, and the switches in the settings window."""

    servers: tuple[ServerProfile, ...] = ()  # load_settings fills this in
    always_label: bool = False  # label every message with its channel
    sounds: bool = True  # play a short sound for messages, joins and so on
    quiet_mode: bool = False  # speak only mentions, private messages and important notices
    scripts: bool = True  # run mIRC-style extension scripts from the scripts folder
    review_buffer: bool = True  # Ctrl+Up and Ctrl+Down step through everything printed
    chat_arrows: bool = True  # Alt+Shift+Left and Right step through chat only (Ctrl+ before 3.75)
    review_here: bool = False  # the Alt+Shift reading keys stay in the channel you are in (release 4.34)
    answer_there: bool = False  # Alt+Shift+Y goes to the message's own channel first (release 4.41)
    list_follows: bool = False  # the message list follows the reading keys (release 4.42)
    say_arrived: bool = False  # "End of messages" says how many came while you read back (4.43)
    place_per_channel: bool = False  # each channel keeps its own reading place (release 4.44)
    tab_channels: bool = False  # Tab finishes channel names, #py to #python (release 4.45)
    escape_clears: bool = False  # Escape empties the typing box; Up brings it back (release 4.46)
    warn_not_here: bool = False  # "bob is not in #test" after "bob: hi" (release 4.47)
    suggest_commands: bool = False  # "Did you mean /join?" after /jion (release 4.48)
    forgot_slash: bool = False  # ask before sending "join #python" as a message (release 4.49)
    skip_bots: bool = False  # the reading keys pass over messages from bots (release 4.50)
    say_ago: bool = False  # the reading keys say how long ago each message came (release 4.51)
    skip_short: bool = False  # the reading keys pass over messages like "ok" and "lol" (release 4.56)
    refused_back: bool = False  # a message a channel refused goes back in the typing box (release 4.59)
    ask_split: bool = False  # ask before sending a message that goes in several parts (release 4.60)
    back_on_talk: bool = False  # sending a message while away by /away marks you back (release 4.61)
    quiet_reading: bool = False  # new messages are not spoken while you read back (release 4.64)
    jump_first_unread: bool = False  # Control+J goes to the first unread, not reading them all (4.66)
    shift_enter_action: bool = False  # Shift+Enter sends what you typed as /me (release 4.67)
    say_number: bool = False  # the reading keys say "12 of 40" after each message (release 4.68)
    skip_hushed: bool = False  # the reading keys pass over people you hushed (release 4.69)
    ask_big: bool = False  # ask before sending in a channel of more than BIG_CHANNEL people (4.71)
    ask_repeat: bool = False  # ask before sending what you just sent in the same place (release 4.74)
    say_gap: bool = False  # the reading keys say a long quiet before a message (release 4.80)
    ctrl_backspace: bool = False  # Control+Backspace deletes the word before the cursor (release 4.81)
    enter_reads: bool = False  # Enter in an empty typing box reads the next message (release 4.89)
    # Release 4.90, Away tab, off at first: tell your channels when you go away or come back
    # by hand. The wordings are sent as /me; blank means AWAY_SAID or BACK_SAID.
    away_announce: bool = False
    back_stats: bool = False  # coming back also says why and how long you were away (release 4.91)
    skip_hidden: bool = False  # the reading keys pass over messages /hidewords hides (release 4.92)
    # /personnote (release 4.93): (server id, nickname in lower case, your note) each.
    person_notes: tuple[tuple[str, str, str], ...] = ()
    # /personvoice (release 4.94): (server id, nickname in lower case, "speed|voice") each.
    person_voices: tuple[tuple[str, str, str], ...] = ()
    note_on_join: bool = False  # say your /personnote when they join a channel you are in (release 4.98)
    typing_click: bool = False  # someone typing: a click and their name (release 5.0)
    emoji_codes: bool = False  # :smile: in what you send becomes the emoji (release 7.3)
    emoji_names: bool = False  # the program's own speech says emoji by name (release 7.4)
    wait_to_send: bool = False  # Enter waits 3 seconds before sending; Escape takes it back (release 8.0)
    away_on_lock: bool = False  # locking the computer marks you away (release 8.4)
    start_where_left: bool = False  # open on the place you were in when you closed (release 8.5)
    last_place: tuple[str, ...] = ()  # (server id, channel) you were in when you closed (release 8.5)
    send_wait: int = 3  # seconds a message waits before it is sent, 1 to 10, /sendwait (release 8.6)
    typing_name: str = "always"  # with the typing click: "always", "minute" or "never" (release 9.5)
    keep_typed: bool = False  # what you typed is there for Up and Down after a restart (release 8.7)
    typed_lines: tuple[str, ...] = ()  # those lines, oldest first (release 8.7)
    capital_start: bool = False  # what you send starts with a capital letter (release 8.2)
    ask_close: bool = False  # ask before closing with something not sent yet (release 8.3)
    # (wrong, right) word fixes made in what you send, with /autofix (release 8.1)
    auto_fixes: tuple[tuple[str, str], ...] = ()
    calm_capitals: bool = False  # words written in capitals are said in ordinary letters (release 7.9)
    people_notes: bool = False  # the people list says your /personnote after a name (release 6.6)
    place_once: bool = False  # say a channel's name only when it changes (release 6.1)
    move_counts: bool = False  # moving to a place says how many new messages it has (release 5.9)
    tab_words: bool = False  # Tab finishes words people used in the channel (release 6.0)
    channel_wakes: bool = False  # "#python wakes up" after 10 minutes of quiet there (release 5.6)
    typing_everywhere: bool = False  # ...in every channel you are in, not only the one in front (5.2)
    away_said: str = ""
    back_said: str = ""
    repeat_shortcuts: bool = True  # Ctrl+1 to 9 and Ctrl+0
    speak_new: bool = True  # speak new messages as they arrive (Alt+S, /speech)
    speak_own: bool = False  # also speak the messages you send
    # Release 2.11: what speaks (ui/speech.py), a Windows voice's voice and speed, and braille.
    speak_with: str = "auto"  # one of SPEAK_WITH
    voice_name: str = ""  # blank for the voice's own default
    voice_rate: int = 50  # 0 to 100; 50 is the voice's own speed
    braille: bool = False  # what is said also goes to the braille display
    read_formatting: bool = False  # say bold and colours in messages, such as [bold: hi] (2.12)
    short_links: bool = False  # say a web address as just its site: "link to example.com" (links.py)
    quiet_own: bool = False  # quiet mode also silences the messages you send
    spell_check: bool = False  # Control+D says the misspelt words in the typing box (spelling.py)
    ignored: tuple[str, ...] = ()  # nicknames whose messages are hidden (/ignore)
    # Answer CTCP requests, which tell whoever asks which client you use and your time.
    ctcp_replies: bool = True
    # File transfers and direct chats with people (dcc.py). Off, as they show people your address.
    dcc: bool = False
    # The DCC tab (dcc_choices.py), each blank for the program to work it out:
    dcc_folder: str = ""  # where received files go; blank is Downloads\SimpleIRC
    dcc_ports: str = ""  # the ports people connect to when you send, such as 5000-5010
    dcc_address: str = ""  # your internet address, to give people
    show_times: bool = False  # the time in front of each line in the message list
    chat_logs: bool = False  # a file for each channel and conversation each day (chat_logs.py)
    scripts_ask_raw: bool = True  # a script must ask you before its first /raw line
    scripts_raw_allowed: tuple[str, ...] = ()  # scripts you said may send raw lines (file names, lower case)
    # Other words that count as mentioning you, besides your nickname, such as your real name.
    mention_words: tuple[str, ...] = ()
    # How much is spoken in each channel or conversation that is not "all" (/speak):
    # (the server's id, the place in small letters, "mentions" or "off").
    place_speech: tuple[tuple[str, str, str], ...] = ()
    # Separate windows for each server's status, channel and conversation (buffers_support.py).
    buffers: bool = False
    speak_shown_only: bool = False  # with separate windows: speak only the one you are in, and mentions
    people_list: bool = False  # the people in the channel you are in, beside the messages (people_support.py)
    people_enter_query: bool = False  # Enter on a name talks privately, instead of typing the name
    bouncers: bool = False  # ZNC and soju: quiet playback, *status, soju's networks (release 2.9)
    op_menu_when_op: bool = False  # the people menu's operator choices only where you are one (2.8)
    # Your own shortcut keys, on top of the ones the program comes with (/bind, key_bindings.py):
    # (key, command), and an empty command means the key does nothing.
    key_bindings: tuple[tuple[str, str], ...] = ()
    # Sound packs (sound_choices.py): the pack in use, "" for the program's own sounds,
    # and (event, choice) for an event that plays something else, or "off".
    # IRCv3 (capabilities.py), each only on servers that offer it:
    echo_messages: bool = False  # your messages are shown as the server sends them back
    chat_history: bool = False  # recent messages are asked for when you join a channel
    hear_typing: bool = False  # say when someone is typing to you privately
    share_typing: bool = False  # let whoever you are typing to know
    read_markers: bool = False  # share where you have read up to with your other devices
    check_updates: bool = False  # once a day, ask whether a new version is out (update_check.py)
    whois_window: bool = False  # /whois and Control+Shift+W answer in the who-is window (release 2.4)
    sound_pack: str = ""
    event_sounds: tuple[tuple[str, str], ...] = ()
    # Release 1.11: (pack, percent) for packs not at 100 percent ("standard" for Standard),
    # and (server id, place, mode) for channels whose sounds you changed with /channelsound.
    pack_volumes: tuple[tuple[str, int], ...] = ()
    place_sounds: tuple[tuple[str, str, str], ...] = ()
    # The friends list (/notify, notify.py): (the server's id, nickname).
    notify_list: tuple[tuple[str, str], ...] = ()
    notify_speak: bool = True  # say when a friend comes online or goes offline
    notify_first: bool = True  # say who on the list is online when you connect
    # Notifications tab (alerts.py), for mentions and private messages when the program is not in front:
    toasts: bool = False  # a Windows notification, saying who and where
    toast_message: bool = False  # ...and what was said
    flash_taskbar: bool = False  # flash the taskbar button
    tray: bool = False  # closing the window keeps the program running in the system tray
    # Away tab (auto_away.py): minutes without using the computer before you are marked
    # away (0 for never), and the away message (blank for the usual one).
    away_minutes: int = 0
    away_message: str = ""
    # Release 2.6, /channelnoise: (the server's id, the channel in small letters, "recent" or
    # "none") for each channel not showing all joins, leaves and nickname changes.
    channel_noise: tuple[tuple[str, str, str], ...] = ()
    # Release 2.7, sending safely:
    say_parts: bool = False  # say "Sent in 3 parts" when a long message is split
    ask_paste: bool = False  # pasting several lines asks whether to send them (paste_lines.py)
    missed_summary: bool = False  # coming back says what you missed while away (missed.py, release 2.5)
    # Release 3.3, Privacy tab: lock each server's commands sent after connecting, and
    # channel passwords, the way server passwords are (a backup then leaves them out).
    lock_more: bool = False
    # Release 3.4, Window tab: long and pasted messages as one message (multiline.py, IRCv3).
    multiline: bool = False
    # Releases 3.5 to 3.7, Window tab (message_actions.py, IRCv3): replies, deleting your
    # messages and hearing others deleted, and reactions.
    replies: bool = False
    redaction: bool = False
    reply_mentions: bool = False  # Speech tab, release 3.8: replies and reactions to you count as mentions
    reactions: bool = False
    # Release 3.12, Window tab: say the server's FAIL, WARN and NOTE lines (server_notes.py).
    server_notes: bool = False
    # Release 3.13, Window tab: follow a channel the server renames (channel_rename.py, IRCv3).
    channel_renames: bool = False
    # Releases 3.15 to 3.18 (IRCv3), all off at first. Window tab: register the server's own
    # way (account_registration.py), /setname and others' real name changes, and profiles
    # (profiles.py). Speech tab: people signing in to and out of their accounts, and
    # invites to other people in your channels.
    account_registration: bool = False
    real_names: bool = False
    profiles: bool = False
    account_notices: bool = False
    invite_notices: bool = False
    # Releases 3.19 and 3.20 (IRCv3), Speech tab, off at first: say "(bot)" after a bot's
    # name, and the channel a private message is about, when the sender's program says.
    mark_bots: bool = False
    channel_context: bool = False
    # Release 3.22, Speech tab: words said another way, (word, said as) each (say_as.py).
    say_as: tuple[tuple[str, str], ...] = ()
    # Releases 3.25 and 3.27, Window tab, off at first: keep reminders and messages for
    # later when the program closes (reminders.py), and keep half-typed text for each
    # channel (drafts.py).
    keep_reminders: bool = False
    keep_drafts: bool = False
    # Release 3.24, /channelwords: words that count as mentions in one channel only,
    # (server id, channel in irc_lower, words separated by ", ") each.
    place_mentions: tuple[tuple[str, str, str], ...] = ()
    # Release 3.29, /channelvoice: a Windows voice for one channel's messages,
    # (server id, place in irc_lower, "speed|voice name") each.
    place_voices: tuple[tuple[str, str, str], ...] = ()
    # Release 3.34, Away tab, off at first: answer each private message once while away.
    away_reply: bool = False
    # Release 3.35, /phrase: saved phrases, (name or "", text) each, Alt+Shift+1 to 9.
    phrases: tuple[tuple[str, str], ...] = ()
    # Release 3.36, /quiethours: quiet mode by itself between two times, "22:00-07:00".
    quiet_hours: str = ""
    # Release 3.37, /hush: people whose channel messages are shown but not spoken.
    hushed: tuple[str, ...] = ()
    # Releases 3.38 and 3.39, Speech tab, off at first: say how many people are in a
    # channel when you join it, and a channel's topic when you go to it.
    join_count: bool = False
    topic_on_move: bool = False
    # Release 3.40, /speakwords: say at most this many words of a new message (0, all).
    speak_words: int = 0
    # Release 3.41, /personsound: (nickname, sound) each.
    person_sounds: tuple[tuple[str, str], ...] = ()
    # Release 3.42, Privacy tab, off at first: say the titles of web pages people link to.
    link_titles: bool = False
    # Release 3.44, /hidewords: channel messages with any of these words are hidden.
    hidden_words: tuple[str, ...] = ()
    # Release 3.45, /channelnote: (server id, place in irc_lower, your note) each.
    place_notes: tuple[tuple[str, str, str], ...] = ()
    # Release 3.49, Keys tab, off at first: Up and Down bring back only what you typed in
    # the channel you are in (typing_helpers.py).
    history_per_place: bool = False
    # Release 3.76, Speech tab, off at first: "* bob waves" is said "bob waves".
    actions_without_star: bool = False
    # Release 3.77, Keys tab, off at first: Tab finishes /commands as well as names.
    tab_commands: bool = False
    # Release 3.80, Speech tab, off at first: "loooool" is said "lool".
    short_repeats: bool = False
    # Release 4.0, /nowplaying words: your own words instead of "is listening to"; "" for those.
    now_playing_words: str = ""
    # Release 4.1, Notifications tab, off at first: say a new song when one starts (now_playing.py).
    song_changes: bool = False
    # Release 4.8, /todo: your to-do list, in the order added.
    todos: tuple[str, ...] = ()
    recent_emoji: tuple[str, ...] = ()  # the emoji you used last, newest first (release 7.5)
    # Release 4.14, /slap words: your own words instead of the trout; "" for those.
    slap_words: str = ""
    # Release 4.18, Notifications tab, off at first: say the time on the hour (time_tools.py).
    hourly_time: bool = False
    # Release 4.26, Speech tab, off at first: when one person sends several messages in a
    # row, say their name only for the first (main_window.show_message).
    name_once: bool = False
    # Release 3.56, /pin: favourite channels, (server id, place, "pin") each, in the order pinned.
    pinned: tuple[tuple[str, str, str], ...] = ()


DEFAULT_PROFILE = ServerProfile()
DEFAULT_SETTINGS = Settings()

MAX_IGNORED = 500  # most nicknames on the ignore list
MAX_RAW_ALLOWED = 200  # most scripts remembered as allowed to send raw lines
MAX_MENTION_WORDS = 50  # most words that count as mentions
MAX_PLACE_SPEECH = 500  # most channels and conversations with their own speech setting
MAX_NOTIFY = 200  # most names on one server's friends list
MAX_AWAY_MINUTES = 24 * 60  # the longest wait before auto-away
MAX_AWAY_MESSAGE = 200  # the longest away message
AWAY_SAID = "is now away: {reason}"  # what your channels see, after your name, when you go away (4.90)
BACK_SAID = "is back"  # and when you come back
BACK_STATS_SAID = "is back, has been {reason} for {time}"  # with back_stats (release 4.91)
# For /speak: "all" is the default, and is not saved. "friends" (release 6.4) is only typed:
# Control+Shift+B, /speak next, goes through the first three, as before.
SPEECH_MODES = ("all", "mentions", "off", "friends")
NOISE_MODES = ("all", "recent", "none")  # for /channelnoise: "all" is the default, and is not saved
BROKEN_FILE = "settings.broken.json"  # where a damaged settings file is kept
LEGACY_KEYS = ("server", "port", "nick", "channels")  # from when there was only one server
MAX_ALT_NICKS = 5  # most second-choice nicknames
MAX_CONNECT_COMMANDS = 20  # most lines sent after connecting


def settings_path() -> Path:
    return data_folder() / "settings.json"


def is_first_run() -> bool:
    """Whether the program has never saved its settings here."""
    return not settings_path().exists()


def new_profile_id() -> str:
    return uuid.uuid4().hex[:8]


def default_name(server: str) -> str:
    """irc.libera.chat becomes Libera."""
    parts = [p for p in server.split(".") if p]
    base = parts[-2] if len(parts) >= 2 else (parts[0] if parts else "Server")
    return base.capitalize()


def tidy_channels(text: str) -> str:
    """Channels as typed, written the usual way: '#linux, #secret password'."""
    return channels_text(parse_channel_keys(text))


def nick_list(text: str) -> list[str]:
    """Second-choice nicknames as typed, separated by commas or spaces."""
    return [word for word in text.replace(",", " ").split() if word]


def command_lines(text: str) -> list[str]:
    """The lines to send after connecting, without blank ones."""
    return [line.strip() for line in text.replace("\0", "").splitlines() if line.strip()]


def validate_profile(
    boxes: dict[str, Any], other_names: list[str]
) -> tuple[ServerProfile, None, None] | tuple[None, str, str]:
    """Check what was typed for one server.
    Returns (profile, None, None) if it is fine, or (None, message, box) if not.
    box says which box to put the cursor in. The profile has no id yet."""
    name = str(boxes.get("name", "")).strip()
    if not name:
        return None, "Enter a name for this server, for example Libera.", "name"
    if name.lower() in [n.lower() for n in other_names]:
        return None, "Another server already has that name. Choose a different one.", "name"
    server = str(boxes.get("server", "")).strip()
    if not server or " " in server:
        return None, "Enter a server address, for example irc.libera.chat.", "server"
    try:
        port = int(str(boxes.get("port", "")).strip())
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        return None, "The port must be a number from 1 to 65535. Libera.Chat uses 6697.", "port"
    nick = str(boxes.get("nick", "")).strip()
    if nick_problem(nick):
        return None, nick_problem(nick), "nick"
    account = str(boxes.get("account", "")).strip()
    if any(c.isspace() or c == "\0" for c in account):
        return None, "The login name cannot contain spaces.", "account"
    password = str(boxes.get("password", ""))
    if any(c in password for c in "\r\n\0"):
        return None, "The password cannot contain line breaks.", "password"
    alt_nicks = nick_list(str(boxes.get("alt_nicks", "")))
    for alt in alt_nicks:
        if nick_problem(alt):
            return None, f"The second-choice nickname {alt}: " + nick_problem(alt), "alt_nicks"
    if len(alt_nicks) > MAX_ALT_NICKS:
        return None, f"Give at most {MAX_ALT_NICKS} second-choice nicknames.", "alt_nicks"
    commands = command_lines(str(boxes.get("connect_commands", "")))
    for line in commands:
        if not line.startswith("/") or line == "/":
            return (
                None,
                "Each line to send after connecting is a command starting with /, such as "
                f"/msg ChanServ invite #private. This one is not: {line}",
                "connect_commands",
            )
    if len(commands) > MAX_CONNECT_COMMANDS:
        return (
            None,
            f"Give at most {MAX_CONNECT_COMMANDS} lines to send after connecting.",
            "connect_commands",
        )
    bouncer_network = str(boxes.get("bouncer_network", "")).strip()
    if any(c.isspace() or c == "\0" for c in bouncer_network):
        return None, "The bouncer network cannot contain spaces.", "bouncer_network"
    certificate = str(boxes.get("certificate", "")).strip().strip('"')
    if certificate:
        problem = client_certificate.check(certificate)
        if problem:
            return None, problem, "certificate"
    proxy_text = str(boxes.get("proxy", "")).strip()
    problem = proxy.check(proxy_text)
    if problem:
        return None, problem, "proxy"
    profile = ServerProfile(
        name=name,
        server=server,
        port=port,
        nick=nick,
        channels=tidy_channels(str(boxes.get("channels", ""))),
        autoconnect=bool(boxes.get("autoconnect", True)),
        account=account,
        password=password,
        certificate=certificate,
        proxy=proxy_text,
        alt_nicks=", ".join(alt_nicks),
        regain=bool(boxes.get("regain", False)),
        connect_commands="\n".join(commands),
        bouncer_network=bouncer_network,
        scram=bool(boxes.get("scram", False)),
        trust_own_certificate=bool(boxes.get("trust_own_certificate", False)),
    )
    return profile, None, None


def clean_profile(
    raw: object, taken_names: set[str], taken_ids: set[str], locked_out: list[str] | None = None
) -> ServerProfile | None:
    """Tidy one server read from the settings file. Returns None if it is unusable.
    If its locked password cannot be unlocked, it has no password, and its name
    is added to locked_out."""
    if not isinstance(raw, dict):
        return None

    def pick(key: str) -> Any:
        default = getattr(DEFAULT_PROFILE, key)
        value = raw.get(key, default)
        return value if type(value) is type(default) else default

    server = pick("server").strip()
    if not server or " " in server:
        return None
    port = pick("port")
    if not 1 <= port <= 65535:
        port = DEFAULT_PROFILE.port
    nick = pick("nick").strip()
    if not nick or " " in nick:
        nick = DEFAULT_PROFILE.nick
    # A missing name is worked out from the address, not taken from the default server.
    given = raw.get("name")
    base = (given.strip() if isinstance(given, str) else "") or default_name(server)
    name, number = base, 2
    while name.lower() in taken_names:
        name = f"{base} {number}"
        number += 1
    ident = raw.get("id")
    if not isinstance(ident, str) or not ident or ident in taken_ids:
        ident = new_profile_id()
        while ident in taken_ids:
            ident = new_profile_id()
    return ServerProfile(
        id=ident,
        name=name,
        server=server,
        port=port,
        nick=nick,
        channels=tidy_channels(read_locked(raw, "channels", name, locked_out) or pick("channels")),
        autoconnect=pick("autoconnect"),
        account=pick("account").strip(),
        password=read_password(raw, name, locked_out),
        certificate=pick("certificate").strip(),  # not checked here: a missing file is said when connecting
        proxy=pick("proxy").strip(),  # checked when connecting, which says what is wrong
        alt_nicks=", ".join([n for n in nick_list(pick("alt_nicks")) if not nick_problem(n)][:MAX_ALT_NICKS]),
        regain=pick("regain"),
        connect_commands="\n".join(
            [
                line
                for line in command_lines(
                    read_locked(raw, "connect_commands", name, locked_out) or pick("connect_commands")
                )
                if line.startswith("/")
            ][:MAX_CONNECT_COMMANDS]
        ),
        bouncer_network="".join(pick("bouncer_network").split()),
        scram=pick("scram"),
        trust_own_certificate=pick("trust_own_certificate"),
    )


def read_password(raw: dict[str, Any], name: str, locked_out: list[str] | None) -> str:
    """The password saved for one server: unlocked, or plain from an earlier version."""
    saved = raw.get("password_locked")
    if isinstance(saved, str) and saved:
        password = secret.unlock(saved)
        if password is not None and not any(c in password for c in "\r\n\0"):
            return password
        if locked_out is not None:
            locked_out.append(name)
        return ""
    plain = raw.get("password", "")
    return plain if isinstance(plain, str) else ""


def read_locked(raw: dict[str, Any], key: str, name: str, locked_out: list[str] | None) -> str:
    """A server's channels or commands saved locked (release 3.3), unlocked; blank
    if there are none, or they cannot be unlocked, which is said like a password."""
    saved = raw.get(key + "_locked")
    if not isinstance(saved, str) or not saved:
        return ""
    text = secret.unlock(saved)
    if text is None or "\0" in text:
        if locked_out is not None and name not in locked_out:
            locked_out.append(name)
        return ""
    return text


def lock_more(server: dict[str, Any]) -> None:
    """Lock one server's commands, and its channels if any has a password (release 3.3).
    Whatever Windows cannot lock is saved as it is, so connecting keeps working."""
    commands = server.get("connect_commands", "")
    if commands:
        locked = secret.lock(commands)
        if locked is not None:
            server["connect_commands_locked"] = locked
            server["connect_commands"] = ""
    channels = server.get("channels", "")
    keys = parse_channel_keys(channels)
    if any(key for _channel, key in keys):
        locked = secret.lock(channels)
        if locked is not None:
            server["channels_locked"] = locked
            server["channels"] = ", ".join(channel for channel, _key in keys)


def read_settings() -> tuple[Settings, str]:
    """Read saved settings. Returns (settings, problem).

    Anything missing or broken in the file falls back to the default. Settings
    saved by older versions, which had a single server, are carried over.

    problem is "" when all is well. If the file is there but damaged, the
    default settings are used, and problem is a sentence to tell you so. The
    damaged file is first copied to settings.broken.json, so your servers can
    still be found in it even after the settings are saved again."""
    path = settings_path()
    try:
        loaded = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return settings_from_data({}), ""  # the first time the program runs
    except OSError as error:
        return settings_from_data({}), (
            f"Your settings file could not be read ({error.strerror or error}), "
            "so the default settings are in use for now."
        )
    except ValueError:
        loaded = None  # not JSON at all
    if not isinstance(loaded, dict):
        return settings_from_data({}), keep_broken_file(path)
    locked_out: list[str] = []
    settings = settings_from_data(loaded, locked_out)
    if has_plain_password(loaded):
        save_settings(settings)  # lock passwords saved by an earlier version, straight away
    if locked_out:
        return settings, (
            f"The saved password for {', '.join(locked_out)} could not be unlocked. "
            "It was probably saved on another computer or by another Windows account. "
            "Type it again in the settings window to sign in."
        )
    return settings, ""


def has_plain_password(data: dict[str, Any]) -> bool:
    """Whether the settings file holds a password that is not locked."""
    servers = data.get("servers")
    return isinstance(servers, list) and any(
        isinstance(raw, dict) and isinstance(raw.get("password"), str) and raw["password"] for raw in servers
    )


def keep_broken_file(path: Path) -> str:
    """Copy a damaged settings file out of the way. Returns what to tell you."""
    broken = path.with_name(BROKEN_FILE)
    try:
        shutil.copyfile(path, broken)
    except OSError:
        return (
            "Your settings file is damaged, so the default settings are in use. "
            "A copy of it could not be kept, so saving your settings will replace it."
        )
    return (
        "Your settings file is damaged, so the default settings are in use. "
        f"The damaged file was kept as {BROKEN_FILE} in {path.parent}."
    )


def load_settings() -> Settings:
    """Read saved settings, without saying whether anything was wrong."""
    return read_settings()[0]


def settings_from_data(data: dict[str, Any], locked_out: list[str] | None = None) -> Settings:
    """Turn what was read from the settings file into Settings, checking every value.
    Servers whose password could not be unlocked are named in locked_out."""
    switches = {}
    for item in fields(Settings):
        default = getattr(DEFAULT_SETTINGS, item.name)
        if item.name in (
            "servers",
            "ignored",
            "mention_words",
            "place_speech",
            "channel_noise",
            "scripts_raw_allowed",
            "key_bindings",
            "event_sounds",
            "pack_volumes",
            "place_sounds",
            "dcc_folder",
            "dcc_ports",
            "dcc_address",
            "notify_list",
            "away_minutes",
            "away_message",
            "away_said",
            "back_said",
            "speak_with",
            "voice_name",
            "voice_rate",
            "say_as",
            "auto_fixes",
            "place_mentions",
            "place_voices",
            "phrases",
            "quiet_hours",
            "hushed",
            "speak_words",
            "person_sounds",
            "hidden_words",
            "place_notes",
            "person_notes",
            "person_voices",
            "pinned",
            "todos",
            "recent_emoji",
            "last_place",
            "send_wait",
            "typed_lines",
            "typing_name",
        ):
            continue
        if type(data.get(item.name)) is type(default):
            switches[item.name] = data[item.name]
    switches["ignored"] = clean_ignored(data.get("ignored"))
    switches["mention_words"] = clean_mention_words(data.get("mention_words"))
    switches["place_speech"] = clean_place_speech(data.get("place_speech"))
    switches["channel_noise"] = clean_place_speech(data.get("channel_noise"), NOISE_MODES)
    switches["scripts_raw_allowed"] = clean_raw_allowed(data.get("scripts_raw_allowed"))
    switches["key_bindings"] = clean_bindings(data.get("key_bindings"))
    switches["sound_pack"] = clean_pack(data.get("sound_pack"))
    switches["event_sounds"] = clean_event_sounds(data.get("event_sounds"))
    switches["pack_volumes"] = clean_pack_volumes(data.get("pack_volumes"))
    switches["place_sounds"] = clean_place_sounds(data.get("place_sounds"))
    switches["dcc_folder"] = clean_folder(data.get("dcc_folder"))
    switches["dcc_ports"] = clean_ports(data.get("dcc_ports"))
    switches["dcc_address"] = clean_address(data.get("dcc_address"))
    switches["notify_list"] = clean_notify_list(data.get("notify_list"))
    switches["away_minutes"] = clean_away_minutes(data.get("away_minutes"))
    switches["away_message"] = clean_away_message(data.get("away_message"))
    switches["away_said"] = clean_away_message(data.get("away_said"))  # release 4.90
    switches["back_said"] = clean_away_message(data.get("back_said"))
    switches.update(clean_speech_choice(data))
    switches["say_as"] = say_as.clean(data.get("say_as"))
    switches["auto_fixes"] = say_as.clean(data.get("auto_fixes"))  # release 8.1
    switches["place_mentions"] = clean_place_mentions(data.get("place_mentions"))
    switches["place_voices"] = clean_place_voices(data.get("place_voices"))
    switches["phrases"] = clean_phrases(data.get("phrases"))
    switches["quiet_hours"] = clean_quiet_hours(data.get("quiet_hours"))
    switches["hushed"] = clean_ignored(data.get("hushed"))  # nicknames, as the ignore list
    switches["speak_words"] = clean_speak_words(data.get("speak_words"))
    switches["person_sounds"] = clean_person_sounds(data.get("person_sounds"))
    switches["hidden_words"] = clean_mention_words(data.get("hidden_words"))  # words, as mention words
    switches["place_notes"] = clean_place_notes(data.get("place_notes"))
    switches["person_notes"] = clean_place_notes(data.get("person_notes"))  # release 4.93, kept the same way
    switches["person_voices"] = clean_place_voices(data.get("person_voices"))  # release 4.94, the same way
    switches["pinned"] = clean_pinned(data.get("pinned"))
    switches["todos"] = clean_todos(data.get("todos"))
    switches["recent_emoji"] = clean_recent_emoji(data.get("recent_emoji"))
    switches["last_place"] = clean_last_place(data.get("last_place"))  # release 8.5
    switches["send_wait"] = clean_send_wait(data.get("send_wait"))  # release 8.6
    switches["typing_name"] = clean_typing_name(data.get("typing_name"))  # release 9.5
    switches["typed_lines"] = clean_typed_lines(data.get("typed_lines"))  # release 8.7

    if isinstance(data.get("servers"), list):
        raw_servers = data["servers"]
    elif any(key in data for key in LEGACY_KEYS):
        raw_servers = [{key: data[key] for key in LEGACY_KEYS if key in data}]
    else:
        raw_servers = [asdict(DEFAULT_PROFILE)]  # the first time the program runs

    servers: list[ServerProfile] = []
    names: set[str] = set()
    ids: set[str] = set()
    for raw in raw_servers:
        profile = clean_profile(raw, names, ids, locked_out)
        if profile:
            servers.append(profile)
            names.add(profile.name.lower())
            ids.add(profile.id)
    return Settings(servers=tuple(servers), **switches)


def clean_raw_allowed(raw: object) -> tuple[str, ...]:
    """The scripts allowed to send raw lines, from the settings file: plain file names,
    in lower case, no repeats."""
    if not isinstance(raw, list):
        return ()
    names: list[str] = []
    for item in raw:
        if not isinstance(item, str):
            continue
        name = item.strip().lower()
        if name and not any(c in name for c in "\\/:") and name not in names:
            names.append(name)
    return tuple(names[-MAX_RAW_ALLOWED:])


def clean_ignored(raw: object) -> tuple[str, ...]:
    """The ignore list from the settings file: nicknames only, no repeats."""
    if not isinstance(raw, list):
        return ()
    nicks: list[str] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str) and (nick := item.strip()) and " " not in nick:
            key = irc_lower(nick)
            if key not in seen:
                seen.add(key)
                nicks.append(nick)
    return tuple(nicks[:MAX_IGNORED])


MAX_RECENT_EMOJI = 10


MIN_SEND_WAIT, MAX_SEND_WAIT = 1, 10  # seconds, /sendwait (release 8.6)


def clean_send_wait(raw: object) -> int:
    """Seconds a message waits before it is sent, 1 to 10; 3 if missing or wrong."""
    if isinstance(raw, int) and not isinstance(raw, bool) and MIN_SEND_WAIT <= raw <= MAX_SEND_WAIT:
        return raw
    return 3


# When the typing click says the person's name (release 9.5): every time, at most once a
# minute for each person, or never.
TYPING_NAMES = ("always", "minute", "never")


def clean_typing_name(raw: object) -> str:
    return raw if isinstance(raw, str) and raw in TYPING_NAMES else "always"


MAX_TYPED_KEPT = 100  # lines kept for Up and Down (release 8.7)


def clean_typed_lines(raw: object) -> tuple[str, ...]:
    """The lines you typed, kept between runs: non-blank text of one line each, at most
    MAX_TYPED_KEPT of the newest."""
    if not isinstance(raw, list | tuple):
        return ()
    kept = [line for line in raw if isinstance(line, str) and line.strip() and "\n" not in line]
    return tuple(line[:2000] for line in kept[-MAX_TYPED_KEPT:])


def clean_last_place(raw: object) -> tuple[str, ...]:
    """(server id, channel or private conversation) you were in when you closed (releases
    8.5 and 8.9), or nothing."""
    if (
        isinstance(raw, list | tuple)
        and len(raw) == 2
        and all(isinstance(part, str) and 0 < len(part) <= 200 for part in raw)
        and raw[1][:1] != "="  # a direct chat (DCC) cannot be gone back to
        and not any(c in raw[1] for c in " ,\x07\r\n")
    ):
        return (raw[0], raw[1])
    return ()


def clean_recent_emoji(raw: object) -> tuple[str, ...]:
    """The emoji you used last, from the settings file: short strings, no repeats."""
    if not isinstance(raw, list | tuple):
        return ()
    kept: list[str] = []
    for item in raw:
        if isinstance(item, str) and 0 < len(item) <= 8 and not item.isascii() and item not in kept:
            kept.append(item)
    return tuple(kept[:MAX_RECENT_EMOJI])


def clean_mention_words(raw: object) -> tuple[str, ...]:
    """Words that count as mentions: from the settings file (a list), or as typed in
    the settings window (separated by commas). No blanks, no repeats."""
    if isinstance(raw, str):
        raw = raw.split(",")
    if not isinstance(raw, list | tuple):
        return ()
    words: list[str] = []
    for item in raw:
        if isinstance(item, str):
            word = " ".join(item.split())
            if word and word.lower() not in [w.lower() for w in words]:
                words.append(word[:100])
    return tuple(words[:MAX_MENTION_WORDS])


def clean_place_speech(
    raw: object, modes: tuple[str, ...] = SPEECH_MODES
) -> tuple[tuple[str, str, str], ...]:
    """The /speak choices from the settings file: [server id, place, mode] each.
    Also the /channelnoise choices, with modes NOISE_MODES. The first mode, the
    default, is never kept."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], str] = {}
    for item in raw:
        if (
            isinstance(item, list | tuple)
            and len(item) == 3
            and all(isinstance(part, str) and part for part in item)
            and item[2] in modes[1:]
        ):
            kept[(item[0], irc_lower(item[1]))] = item[2]
    # The newest choices are kept, as they are added at the end.
    return tuple((server, place, mode) for (server, place), mode in list(kept.items())[-MAX_PLACE_SPEECH:])


def clean_place_mentions(raw: object) -> tuple[tuple[str, str, str], ...]:
    """/channelwords from the settings file: [server id, channel, words] each (release 3.24)."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], str] = {}
    for item in raw:
        if isinstance(item, list | tuple) and len(item) == 3 and all(isinstance(part, str) for part in item):
            words = clean_mention_words(item[2])
            if item[0] and item[1] and words:
                kept[(item[0], irc_lower(item[1]))] = ", ".join(words)
    return tuple((server, place, words) for (server, place), words in list(kept.items())[-MAX_PLACE_SPEECH:])


def place_words(table: tuple[tuple[str, str, str], ...], server: str, place: str) -> tuple[str, ...]:
    """The mention words of one channel (release 3.24)."""
    key = (server, irc_lower(place))
    return next((clean_mention_words(words) for s, p, words in table if (s, p) == key), ())


def with_place_words(
    table: tuple[tuple[str, str, str], ...], server: str, place: str, words: tuple[str, ...]
) -> tuple[tuple[str, str, str], ...]:
    """table with one channel's mention words changed; none takes it out."""
    key = (server, irc_lower(place))
    kept = tuple(item for item in table if (item[0], item[1]) != key)
    return (*kept, (*key, ", ".join(words)))[-MAX_PLACE_SPEECH:] if words else kept


MAX_PLACE_NOTE = 300


def clean_place_notes(raw: object) -> tuple[tuple[str, str, str], ...]:
    """/channelnote from the settings file: [server id, place, note] each (release 3.45)."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], str] = {}
    for item in raw:
        if isinstance(item, list | tuple) and len(item) == 3 and all(isinstance(p, str) for p in item):
            note = " ".join(item[2].split())[:MAX_PLACE_NOTE]
            if item[0] and item[1] and note:
                kept[(item[0], irc_lower(item[1]))] = note
    return tuple((server, place, note) for (server, place), note in list(kept.items())[-MAX_PLACE_SPEECH:])


MAX_TODOS = 50
MAX_TODO = 200


def clean_todos(raw: object) -> tuple[str, ...]:
    """/todo from the settings file: one line each, not blank, not too long (release 4.8)."""
    if not isinstance(raw, list | tuple):
        return ()
    items = [" ".join(item.split())[:MAX_TODO] for item in raw if isinstance(item, str)]
    return tuple(item for item in items if item)[:MAX_TODOS]


MAX_PINNED = 30


def clean_pinned(raw: object) -> tuple[tuple[str, str, str], ...]:
    """/pin from the settings file: [server id, place, "pin"] each (release 3.56)."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], None] = {}
    for item in raw:
        usable = isinstance(item, list | tuple) and len(item) == 3 and all(isinstance(p, str) for p in item)
        if usable and item[0] and item[1].strip():
            kept[(item[0], irc_lower(item[1].strip()))] = None
    return tuple((server, place, "pin") for server, place in list(kept)[:MAX_PINNED])


def place_note(table: tuple[tuple[str, str, str], ...], server: str, place: str) -> str:
    """Your note for one place, or ""."""
    key = (server, irc_lower(place))
    return next((note for s, p, note in table if (s, p) == key), "")


def with_place_note(
    table: tuple[tuple[str, str, str], ...], server: str, place: str, note: str
) -> tuple[tuple[str, str, str], ...]:
    """table with one place's note changed; an empty note takes it out."""
    key = (server, irc_lower(place))
    kept = tuple(item for item in table if (item[0], item[1]) != key)
    return (*kept, (*key, note))[-MAX_PLACE_SPEECH:] if note else kept


MIN_SPEAK_WORDS = 5
MAX_SPEAK_WORDS = 500
PERSON_SOUNDS = ("mention", "private", "join", "leave", "connect", "disconnect", "notify")


def clean_speak_words(raw: object) -> int:
    """/speakwords from the settings file: 0 for all, or MIN_SPEAK_WORDS to MAX_SPEAK_WORDS."""
    if not isinstance(raw, int) or isinstance(raw, bool):
        return 0
    return raw if MIN_SPEAK_WORDS <= raw <= MAX_SPEAK_WORDS else 0


def clean_person_sounds(raw: object) -> tuple[tuple[str, str], ...]:
    """/personsound from the settings file: [nickname, sound] each (release 3.41)."""
    if not isinstance(raw, list):
        return ()
    kept: dict[str, tuple[str, str]] = {}
    for item in raw:
        if isinstance(item, list | tuple) and len(item) == 2 and all(isinstance(p, str) for p in item):
            nick, sound = item[0].strip(), item[1]
            if nick and " " not in nick and sound in PERSON_SOUNDS:
                kept[irc_lower(nick)] = (nick, sound)
    return tuple(kept.values())[-MAX_IGNORED:]


def person_sound(table: tuple[tuple[str, str], ...], nick: str) -> str:
    """The sound chosen for nick, or ""."""
    key = irc_lower(nick)
    return next((sound for name, sound in table if irc_lower(name) == key), "")


MAX_PHRASES = 9
MAX_PHRASE_TEXT = 400
QUIET_HOURS = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)$")


def clean_phrases(raw: object) -> tuple[tuple[str, str], ...]:
    """/phrase from the settings file: [name, text] each, at most MAX_PHRASES (release 3.35)."""
    if not isinstance(raw, list):
        return ()
    kept: list[tuple[str, str]] = []
    names: set[str] = set()
    for item in raw:
        if not (isinstance(item, list | tuple) and len(item) == 2 and all(isinstance(p, str) for p in item)):
            continue
        name, text = " ".join(item[0].split()), " ".join(item[1].split())[:MAX_PHRASE_TEXT]
        if not text or " " in name or (name and name.lower() in names):
            continue
        names.add(name.lower())
        kept.append((name, text))
    return tuple(kept[:MAX_PHRASES])


def clean_quiet_hours(raw: object) -> str:
    """/quiethours from the settings file: "22:00-07:00", or "" for none (release 3.36)."""
    if not isinstance(raw, str):
        return ""
    found = QUIET_HOURS.match(raw)
    if found is None or raw[:5] == raw[6:]:
        return ""
    return raw


def voice_value(voice: str, rate: int) -> str:
    """How one channel's voice is kept: "speed|voice name" (release 3.29)."""
    return f"{max(0, min(100, rate))}|{voice[:MAX_VOICE_NAME]}"


def parse_voice(value: str) -> tuple[str, int] | None:
    """(voice name, speed) from "speed|voice name", or None if it is not one."""
    rate, bar, voice = value.partition("|")
    if not bar or not voice.strip() or not rate.isdigit() or int(rate) > 100:
        return None
    return voice, int(rate)


def clean_place_voices(raw: object) -> tuple[tuple[str, str, str], ...]:
    """/channelvoice from the settings file: [server id, place, "speed|voice"] each (release 3.29)."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], str] = {}
    for item in raw:
        if (
            isinstance(item, list | tuple)
            and len(item) == 3
            and all(isinstance(part, str) and part for part in item)
        ):
            found = parse_voice(item[2])
            if found:
                kept[(item[0], irc_lower(item[1]))] = voice_value(*found)
    return tuple((server, place, value) for (server, place), value in list(kept.items())[-MAX_PLACE_SPEECH:])


def place_voice(table: tuple[tuple[str, str, str], ...], server: str, place: str) -> tuple[str, int] | None:
    """One place's voice and speed, or None if it is spoken as everything else is."""
    key = (server, irc_lower(place))
    return next((parse_voice(value) for s, p, value in table if (s, p) == key), None)


def with_place_voice(
    table: tuple[tuple[str, str, str], ...], server: str, place: str, voice: str, rate: int
) -> tuple[tuple[str, str, str], ...]:
    """table with one place's voice changed; an empty voice takes it out."""
    key = (server, irc_lower(place))
    kept = tuple(item for item in table if (item[0], item[1]) != key)
    return (*kept, (*key, voice_value(voice, rate)))[-MAX_PLACE_SPEECH:] if voice else kept


# What can speak (release 2.11). ui/speech.py has what each one is called.
SPEAK_WITH = ("auto", "nvda", "jaws", "narrator", "zoomtext", "systemaccess", "onecore", "sapi")
MAX_VOICE_NAME = 200


def clean_speech_choice(data: dict[str, Any]) -> dict[str, Any]:
    """speak_with, voice_name and voice_rate from the settings file, each checked."""
    choice = data.get("speak_with")
    voice = data.get("voice_name")
    rate = data.get("voice_rate")
    return {
        "speak_with": choice if choice in SPEAK_WITH else "auto",
        "voice_name": voice.strip()[:MAX_VOICE_NAME] if isinstance(voice, str) else "",
        "voice_rate": rate if type(rate) is int and 0 <= rate <= 100 else 50,
    }


def clean_away_minutes(raw: object) -> int:
    """Minutes before auto-away, from the settings file or the window: 0 to MAX_AWAY_MINUTES."""
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= MAX_AWAY_MINUTES:
        return 0
    return raw


def clean_away_message(raw: object) -> str:
    """The away message: one line, no formatting codes, at most MAX_AWAY_MESSAGE characters."""
    if not isinstance(raw, str):
        return ""
    text = "".join(c if c.isprintable() else " " for c in raw)
    return " ".join(text.split())[:MAX_AWAY_MESSAGE].strip()


def clean_notify_list(raw: object) -> tuple[tuple[str, str], ...]:
    """The friends list from the settings file: [server id, nickname] each, no repeats,
    at most MAX_NOTIFY for each server."""
    if not isinstance(raw, list):
        return ()
    kept: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for item in raw:
        if not (isinstance(item, list | tuple) and len(item) == 2 and all(isinstance(p, str) for p in item)):
            continue
        server, nick = item[0].strip(), item[1].strip()
        key = (server, irc_lower(nick))
        if not server or nick_problem(nick) or key in seen:
            continue
        if sum(1 for where, _ in kept if where == server) >= MAX_NOTIFY:
            continue
        seen.add(key)
        kept.append((server, nick))
    return tuple(kept)


def with_notify(
    current: tuple[tuple[str, str], ...], server: str, nick: str, add: bool
) -> tuple[tuple[str, str], ...]:
    """current with nick added to, or taken off, one server's friends list."""
    key = (server, irc_lower(nick))
    kept = tuple(item for item in current if (item[0], irc_lower(item[1])) != key)
    return (*kept, (server, nick)) if add else kept


def with_place_speech(
    current: tuple[tuple[str, str, str], ...], server: str, place: str, mode: str
) -> tuple[tuple[str, str, str], ...]:
    """current with one place's speech changed. "all", the default, is not kept."""
    key = irc_lower(place)
    kept = tuple(item for item in current if (item[0], item[1]) != (server, key))
    return kept if mode == "all" else (*kept, (server, key, mode))[-MAX_PLACE_SPEECH:]


def with_channel_renamed(settings: Settings, server: str, old: str, new: str) -> Settings:
    """settings with channel old, on one server, called new instead (release 3.13):
    in the server's saved channels, and in your speech, sounds and joins-and-leaves
    choices for it. The same settings if none of them had it."""
    key, new_key = irc_lower(old), irc_lower(new)

    def moved(current: tuple[tuple[str, str, str], ...]) -> tuple[tuple[str, str, str], ...]:
        if not any((item[0], item[1]) == (server, key) for item in current):
            return current
        kept = tuple(item for item in current if (item[0], item[1]) != (server, new_key))
        return tuple((s, new_key, mode) if (s, p) == (server, key) else (s, p, mode) for s, p, mode in kept)

    servers = []
    for profile in settings.servers:
        channels = parse_channel_keys(profile.channels)
        if profile.id == server and any(irc_lower(name) == key for name, _ in channels):
            renamed = [(new if irc_lower(name) == key else name, password) for name, password in channels]
            profile = replace(profile, channels=channels_text(renamed))
        servers.append(profile)
    return replace(
        settings,
        servers=tuple(servers),
        place_speech=moved(settings.place_speech),
        place_sounds=moved(settings.place_sounds),
        channel_noise=moved(settings.channel_noise),
        place_mentions=moved(settings.place_mentions),  # release 3.24
        place_voices=moved(settings.place_voices),  # release 3.29
        place_notes=moved(settings.place_notes),  # release 3.45
        pinned=moved(settings.pinned),  # release 3.56
    )


def save_settings(settings: Settings) -> bool:
    """Save settings, with passwords locked. Returns True if it worked."""
    data = asdict(settings)
    for server in data["servers"]:
        password = server.pop("password")
        if password:
            locked = secret.lock(password)
            if locked is None:
                server["password"] = password  # Windows could not lock it; keep signing in working
            else:
                server["password_locked"] = locked
        if settings.lock_more:
            lock_more(server)
    try:
        write_safely(settings_path(), json.dumps(data, indent=2))
        return True
    except OSError:
        return False
