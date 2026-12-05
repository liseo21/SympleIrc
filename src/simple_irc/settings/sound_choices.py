"""Which sound plays for each event (version 41). Pure Python, no wx.

A sound pack is a folder inside the sounds folder, holding WAV files named
after the events: join.wav, leave.wav and so on (sounds.py finds them). The
program's own sounds, the files straight inside the sounds folder, are the
Standard pack.

Settings.sound_pack is the pack in use: "" for Standard, or a folder's name.
Settings.event_sounds lets one event play something else: (event, choice),
where choice is a pack's name, "standard", or "off" for no sound. An event not
listed plays what the sound pack has."""

from __future__ import annotations

EVENTS = ("message", "mention", "private", "join", "leave", "connect", "disconnect", "notify")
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
