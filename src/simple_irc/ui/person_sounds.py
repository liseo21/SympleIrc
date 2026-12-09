"""A sound for one person (release 3.41).

  /personsound bob join      bob's channel messages play the join sound, so you
                             know who it is before the name
  /personsound bob off       back to the usual message sound
  /personsound               says who has a sound of their own

The sounds are the ones every sound pack has: mention, private, join, leave,
connect, disconnect and notify. A message that mentions you, and a private
message, keep their own sounds. Kept in the settings, for anyone of that
nickname on any server."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.settings_store import MAX_IGNORED, PERSON_SOUNDS

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /personsound and a nickname, then a sound: "
    + ", ".join(PERSON_SOUNDS)
    + ". /personsound and a nickname, then off, takes it away."
)


def command(frame: MainFrame, argument: str) -> None:
    """/personsound."""
    say = frame.review.speak_now
    table = frame.settings.person_sounds
    words = argument.split()
    if not words:
        if not table:
            say("No one has a sound of their own. " + USAGE)
        else:
            say("Sounds of their own: " + ", ".join(f"{nick}, {sound}" for nick, sound in table) + ".")
        return
    if len(words) != 2:
        say(USAGE)
        return
    nick, sound = words[0].lstrip("@+%&~"), words[1].lower()
    if not nick or any(c in nick for c in "!@*?.#"):
        say("Type just the nickname, like /personsound bob join.")
        return
    key = irc_lower(nick)
    kept = tuple(item for item in table if irc_lower(item[0]) != key)
    if sound == "off":
        if len(kept) == len(table):
            say(f"{nick} has no sound of their own.")
            return
        saved = frame.change_settings(person_sounds=kept)
        told = f"{nick}'s messages play the usual sound again."
    elif sound in PERSON_SOUNDS:
        saved = frame.change_settings(person_sounds=(*kept, (nick, sound))[-MAX_IGNORED:])
        told = f"{nick}'s messages now play the {sound} sound."
        frame.play_sound(sound)
    else:
        say(USAGE)
        return
    say(told if saved else told + " This could not be saved.")
