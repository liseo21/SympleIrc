"""Which sound plays for each event (version 41). Pure Python, no wx.

A sound pack is a folder inside the sounds folder, holding WAV files named
after the events: join.wav, leave.wav and so on (sounds.py finds them). The
program's own sounds, the files straight inside the sounds folder, are the
Standard pack.

Settings.sound_pack is the pack in use: "" for Standard, or a folder's name.
Settings.event_sounds lets one event play something else: (event, choice),
where choice is a pack's name, "standard", or "off" for no sound. An event not
listed plays what the sound pack has.

Release 1.11 added events, a volume for each pack (Settings.pack_volumes) and
sounds for each channel (Settings.place_sounds). The new events play what
played for them before (FALLBACK) unless the pack has its own file for them or
you choose one, so nothing sounds different until you want it to."""

from __future__ import annotations

from simple_irc.protocol.irc_protocol import irc_lower

EVENTS = (
    "message",
    "mention",
    "private",
    "join",
    "leave",
    "connect",
    "disconnect",
    "notify",
    "sent",
    "notice",
    "invite",
    "kicked",
    "dcc",
    "reply",
    "reaction",
    "action",
    "typing",
)
# Release 1.11's events, and what played for each before: "" for nothing. Release 3.9's
# reply and reaction play nothing of their own until you choose a sound or a pack has one:
# a reply to you plays the message sound, as before.
FALLBACK = {
    "sent": "",
    "notice": "message",
    "invite": "private",
    "kicked": "disconnect",
    "dcc": "private",
    "reply": "",
    "reaction": "",
    "action": "",  # release 3.75: someone's /me, only once you choose a sound
    "typing": "",  # release 5.0: plays only with "a click and their name" ticked, never otherwise
}
STANDARD = "standard"
OFF = "off"

# What you can type for each event in /sound. Leaving covers parts, quits and kicks.
EVENT_WORDS = {event: event for event in EVENTS} | {
    "messages": "message",
    "mentions": "mention",
    "pm": "private",
    "joins": "join",
    "part": "leave",
    "parts": "leave",
    "quit": "leave",
    "quits": "leave",
    "leaves": "leave",
    "connected": "connect",
    "disconnected": "disconnect",
    "friends": "notify",
    "friend": "notify",
    "own": "sent",
    "send": "sent",
    "notices": "notice",
    "invites": "invite",
    "kick": "kicked",
    "offer": "dcc",
    "file": "dcc",
    "replies": "reply",
    "reactions": "reaction",
    "react": "reaction",
    "actions": "action",
    "me": "action",
}

# How each event is said.
SPOKEN = {
    "message": "Message sound",
    "mention": "Mention sound",
    "private": "Private message sound",
    "join": "Join sound",
    "leave": "Leave sound",
    "connect": "Connect sound",
    "disconnect": "Disconnect sound",
    "notify": "Friends sound",
    "sent": "Your own message sound",
    "notice": "Notice sound",
    "invite": "Invite sound",
    "kicked": "Sound when you are kicked",
    "dcc": "File or direct chat offer sound",
    "reply": "Sound when someone replies to your message",
    "reaction": "Sound when someone reacts to your message",
    "action": "Sound when someone does an action, with /me",
    "typing": 'Sound when someone starts typing, with "a click and their name" ticked',
}

MAX_NAME = 100  # longest pack name kept
NOT_IN_NAMES = set('/\\:*?"<>|')  # a pack is a folder in the sounds folder, never a path


def clean_choice(raw: object) -> str | None:
    """A pack name, "standard" or "off" as it is kept, or None if it cannot be one."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > MAX_NAME or text in (".", ".."):
        return None
    if any(c in NOT_IN_NAMES or ord(c) < 32 for c in text):
        return None
    if text.lower() in (STANDARD, OFF):
        return text.lower()
    return text


def clean_pack(raw: object) -> str:
    """The sound pack from the settings file: "" (Standard) unless it is a good name."""
    choice = clean_choice(raw)
    return "" if choice in (None, STANDARD, OFF) else choice


def clean_event_sounds(raw: object) -> tuple[tuple[str, str], ...]:
    """The choices for each event from the settings file, without junk, in the order of EVENTS."""
    chosen: dict[str, str] = {}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, (list, tuple)) and len(item) == 2 and item[0] in EVENTS:
                choice = clean_choice(item[1])
                if choice is not None:
                    chosen[item[0]] = choice
    return tuple((event, chosen[event]) for event in EVENTS if event in chosen)


def with_event_sound(
    choices: tuple[tuple[str, str], ...], event: str, choice: str
) -> tuple[tuple[str, str], ...]:
    """choices with event playing choice. "" means the sound pack's, which is not kept."""
    chosen = dict(choices)
    chosen.pop(event, None)
    if choice:
        chosen[event] = choice
    return tuple((e, chosen[e]) for e in EVENTS if e in chosen)


def shown(choice: str) -> str:
    """How a pack or choice is said: "" and "standard" are Standard, "off" is Off."""
    if choice in ("", STANDARD):
        return "Standard"
    return "Off" if choice == OFF else choice


# ---- the volume of each pack (release 1.11) -------------------------------------

MIN_VOLUME = 10  # percent
MAX_VOLUME = 200  # percent: louder than the file may crackle, so not much louder
VOLUME_STEP = 10
MAX_PACK_VOLUMES = 200


def pack_key(pack: str) -> str:
    """The name a pack's volume is kept under: "standard" for the Standard pack."""
    return STANDARD if pack in ("", STANDARD) else pack


def clean_pack_volumes(raw: object) -> tuple[tuple[str, int], ...]:
    """The volume of each pack from the settings file: [pack, percent] each."""
    kept: dict[str, tuple[str, int]] = {}
    if isinstance(raw, list):
        for item in raw:
            if not (isinstance(item, (list, tuple)) and len(item) == 2):
                continue
            choice, percent = clean_choice(item[0]), item[1]
            if choice is None or choice == OFF or isinstance(percent, bool) or not isinstance(percent, int):
                continue
            if MIN_VOLUME <= percent <= MAX_VOLUME and percent != 100:
                kept[choice.casefold()] = (choice, percent)
    return tuple(kept.values())[-MAX_PACK_VOLUMES:]


def volume_of(volumes: tuple[tuple[str, int], ...], pack: str) -> int:
    """A pack's volume in percent: 100 unless you changed it."""
    key = pack_key(pack).casefold()
    return next((percent for name, percent in volumes if name.casefold() == key), 100)


def with_pack_volume(
    volumes: tuple[tuple[str, int], ...], pack: str, percent: int
) -> tuple[tuple[str, int], ...]:
    """volumes with pack at percent. 100, the default, is not kept."""
    key = pack_key(pack)
    kept = tuple(item for item in volumes if item[0].casefold() != key.casefold())
    percent = max(MIN_VOLUME, min(MAX_VOLUME, percent))
    return kept if percent == 100 else (*kept, (key, percent))[-MAX_PACK_VOLUMES:]


# ---- sounds for each channel (release 1.11) -------------------------------------

# "all" is the default and is not kept; "quiet" plays at half the volume;
# "mentions" plays only the mention and private message sounds; "off" plays none.
SOUND_MODES = ("all", "quiet", "mentions", "off")
MAX_PLACE_SOUNDS = 500
QUIET_SHARE = 50  # percent of the volume a quiet channel's sounds play at
LOUD_EVENTS = ("mention", "private", "reply", "reaction")  # what a "mentions" channel still plays


def clean_place_sounds(raw: object) -> tuple[tuple[str, str, str], ...]:
    """The /channelsound choices from the settings file: [server id, place, mode] each."""
    if not isinstance(raw, list):
        return ()
    kept: dict[tuple[str, str], str] = {}
    for item in raw:
        if (
            isinstance(item, (list, tuple))
            and len(item) == 3
            and all(isinstance(part, str) and part for part in item)
            and item[2] in SOUND_MODES[1:]
        ):
            kept[(item[0], irc_lower(item[1]))] = item[2]
    return tuple((server, place, mode) for (server, place), mode in list(kept.items())[-MAX_PLACE_SOUNDS:])


def with_place_sound(
    current: tuple[tuple[str, str, str], ...], server: str, place: str, mode: str
) -> tuple[tuple[str, str, str], ...]:
    """current with one place's sounds changed. "all", the default, is not kept."""
    key = irc_lower(place)
    kept = tuple(item for item in current if (item[0], item[1]) != (server, key))
    return kept if mode == "all" else (*kept, (server, key, mode))[-MAX_PLACE_SOUNDS:]


def place_sound(current: tuple[tuple[str, str, str], ...], server: str, place: str) -> str:
    key = (server, irc_lower(place))
    return next((mode for where, name, mode in current if (where, name) == key), "all")
