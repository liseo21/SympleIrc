"""A Windows voice for one person's messages (release 4.94).

Their new messages are spoken by a Windows voice of its own, at a speed of its
own, so you know who is talking without hearing the name. It comes before a
channel's own voice (/channelvoice). Everything else is spoken as before. Kept
in the settings for each server, by nickname.

  /personvoice               say who has a voice of their own
  /personvoice list          say the Windows voices, numbered
  /personvoice bob           say bob's voice
  /personvoice bob 2         use the second for bob, at its own speed (50)
  /personvoice bob 2 70      use the second, at speed 70 (0 to 100)
  /personvoice bob speed 70  change only the speed
  /personvoice bob off       spoken as everything else is again"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import parse_voice, place_voice, with_place_voice
from simple_irc.ui import speech
from simple_irc.ui.channel_voice import DEFAULT_RATE, speed

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /personvoice list says the Windows voices. /personvoice, a name and a number has "
    "that voice speak their messages, and a speed from 0 to 100 after it changes how fast. "
    "/personvoice, a name and speed and a number changes only the speed, and "
    "/personvoice, a name and off goes back to your usual speech."
)


def command(frame: MainFrame, argument: str) -> None:
    """/personvoice."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None:
        say("Not connected.")
        return
    server = conn.profile.id
    table = frame.settings.person_voices
    words = argument.split()
    voices = speech.all_voices()
    if not words:
        here = [(name, parse_voice(value)) for s, name, value in table if s == server]
        listed = ". ".join(f"{name}: {found[0]}, speed {found[1]}" for name, found in here if found)
        if not listed:
            say("Nobody has a voice of their own on this server. " + USAGE)
        else:
            say(f"{len(here)} with a voice of their own. {listed}.", as_written=True)
        return
    if [word.lower() for word in words] == ["list"]:
        if not voices:
            say("No Windows voices were found on this computer.")
            return
        listed = ". ".join(f"{n}, {name}" for n, name in enumerate(voices, 1))
        say(f"{len(voices)} Windows voices: {listed}. /personvoice, a name and a number uses one.")
        return
    who, rest = words[0], [word.lower() for word in words[1:]]
    current = place_voice(table, server, who)

    def keep(voice: str, rate: int, told: str) -> None:
        saved = frame.change_settings(person_voices=with_place_voice(table, server, who, voice, rate))
        say(told if saved else told + " This could not be saved.")

    if not rest:
        if current is None:
            say(f"{who} is spoken as everything else is. /personvoice list says the voices to choose.")
        else:
            say(f"{who} is spoken by {current[0]}, at speed {current[1]}.")
        return
    if rest == ["off"]:
        if current is None:
            say(f"{who} is already spoken as everything else is.")
            return
        keep("", 0, f"{who} is spoken as everything else is again.")
        return
    if rest[0] == "speed" and len(rest) == 2:
        rate = speed(rest[1])
        if rate is None:
            say(
                f"Give a speed from 0 to 100, such as /personvoice {who} speed 70. "
                "50 is the voice's own speed."
            )
        elif current is None:
            say(f"{who} has no voice of their own yet. /personvoice list says the ones to choose.")
        else:
            keep(current[0], rate, f"{who} is now spoken by {current[0]}, at speed {rate}.")
        return
    if len(rest) in (1, 2) and rest[0].isdigit():
        number = int(rest[0])
        rate = speed(rest[1]) if len(rest) == 2 else (current[1] if current else DEFAULT_RATE)
        if not 1 <= number <= len(voices):
            say(f"There is no voice number {number}. /personvoice list says them.")
        elif rate is None:
            say("Give a speed from 0 to 100 after the number. 50 is the voice's own speed.")
        else:
            voice = voices[number - 1]
            keep(voice, rate, f"{who}'s new messages are now spoken by {voice}, at speed {rate}.")
        return
    say(USAGE)
