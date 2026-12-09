"""A Windows voice for one channel's messages (release 3.29).

New messages in that channel or conversation are spoken by a Windows voice of
its own, at a speed of its own, so you know where they are from without
hearing the name. Everything else is spoken as before, by your screen reader.
The two can speak at the same time. Kept in the settings for each server and
place, and it follows a channel the server renames.

  /channelvoice              say this place's voice
  /channelvoice list         say the Windows voices, numbered
  /channelvoice 2            use the second, at its own speed (50)
  /channelvoice 2 70         use the second, at speed 70 (0 to 100)
  /channelvoice speed 70     change only the speed
  /channelvoice off          spoken as everything else is again

Control+Shift+F7 puts /channelvoice in the typing box."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import place_voice, with_place_voice
from simple_irc.ui import speech

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

DEFAULT_RATE = speech.DEFAULT_RATE
USAGE = (
    "Usage: /channelvoice list says the Windows voices. /channelvoice and a number uses one here, "
    "and a speed from 0 to 100 after it changes how fast. /channelvoice speed and a number changes "
    "only the speed, and /channelvoice off goes back to your usual speech."
)


def speed(word: str) -> int | None:
    return int(word) if word.isdigit() and int(word) <= 100 else None


def command(frame: MainFrame, argument: str) -> None:
    """/channelvoice."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    server, place = conn.profile.id, conn.channel
    current = place_voice(frame.settings.place_voices, server, place)
    words = argument.lower().split()

    def keep(voice: str, rate: int, told: str) -> None:
        table = with_place_voice(frame.settings.place_voices, server, place, voice, rate)
        saved = frame.change_settings(place_voices=table)
        say(told if saved else told + " This could not be saved.")

    if not words:
        if current is None:
            say(
                f"{place} is spoken as everything else is. "
                "/channelvoice list says the Windows voices to choose."
            )
        else:
            say(f"{place} is spoken by {current[0]}, at speed {current[1]}.")
        return
    if words == ["off"]:
        if current is None:
            say(f"{place} is already spoken as everything else is.")
            return
        keep("", 0, f"{place} is spoken as everything else is again.")
        return
    voices = speech.all_voices()
    if words == ["list"]:
        if not voices:
            say("No Windows voices were found on this computer.")
            return
        listed = ". ".join(f"{n}, {name}" for n, name in enumerate(voices, 1))
        say(f"{len(voices)} Windows voices: {listed}. /channelvoice and a number uses one here.")
        return
    if words[0] == "speed" and len(words) == 2:
        rate = speed(words[1])
        if rate is None:
            say("Give a speed from 0 to 100, such as /channelvoice speed 70. 50 is the voice's own speed.")
        elif current is None:
            say(f"{place} has no voice of its own yet. /channelvoice list says the ones to choose.")
        else:
            keep(current[0], rate, f"{place} is now spoken by {current[0]}, at speed {rate}.")
        return
    if len(words) in (1, 2) and words[0].isdigit():
        number = int(words[0])
        rate = speed(words[1]) if len(words) == 2 else (current[1] if current else DEFAULT_RATE)
        if not 1 <= number <= len(voices):
            say(f"There is no voice number {number}. /channelvoice list says them.")
        elif rate is None:
            say("Give a speed from 0 to 100 after the number. 50 is the voice's own speed.")
        else:
            voice = voices[number - 1]
            keep(voice, rate, f"New messages in {place} are now spoken by {voice}, at speed {rate}.")
        return
    say(USAGE)
