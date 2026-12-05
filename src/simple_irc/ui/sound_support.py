"""Choosing sounds (version 41): /soundpack, /sound and /soundsfolder.

F6 goes to the next sound pack, F7 to the next join sound and F8 to the next
leave sound. Each change is said and saved, and the new sound plays so you hear
it straight away (unless sounds are off in settings)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from simple_irc.settings.sound_choices import (
    EVENT_WORDS,
    EVENTS,
    OFF,
    SPOKEN,
    STANDARD,
    shown,
    with_event_sound,
)
from simple_irc.ui import sounds

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

NOT_SAVED = " This could not be saved."
FILE_NAMES = ", ".join(event + ".wav" for event in EVENTS)


class SoundChoices:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def command(self, command: str, argument: str) -> None:
        if command == "soundsfolder":
            self.open_folder()
        elif command == "soundpack":
            self.choose_pack(argument.strip())
        else:
            self.choose_event(argument.strip())

    def open_folder(self) -> None:
        sounds.make_sound_files()  # so the folder is there, with the standard sounds to copy
        folder = sounds.sounds_folder()
        try:
            os.startfile(folder)
        except Exception:
            self.say(f"The sounds folder is {folder}")

    def off_note(self) -> str:
        return "" if self.frame.settings.sounds else " Sounds are off in settings, so nothing plays."

    # ---- the sound pack --------------------------------------------------------

    def choose_pack(self, choice: str) -> None:
        """/soundpack says the pack in use and lists them; /soundpack name, standard
        or next chooses one."""
        current = self.frame.settings.sound_pack
        packs = sounds.pack_names()
        listing = ", ".join(["Standard", *packs])
        if not packs and choice.lower() in ("", "next"):
            self.say(
                "Sound pack: Standard. There are no other sound packs yet. To make one, make a folder "
                "in the sounds folder, and put WAV files in it named after the sounds: "
                f"{FILE_NAMES}. A pack needs only the ones you want to change. /soundsfolder opens it."
            )
            return
        if not choice:
            self.say(
                f"Sound pack: {shown(current)}. The packs are {listing}. "
                "/soundpack and a name chooses one, and /soundpack next, or F6, goes to the next."
            )
            return
        options = ["", *packs]
        if choice.lower() == "next":
            places = [i for i, p in enumerate(options) if p.casefold() == current.casefold()]
            new = options[(places[0] + 1) % len(options)] if places else options[1]
        elif choice.lower() == STANDARD:
            new = ""
        else:
            found = sounds.find_pack(choice)
            if found is None:
                self.say(f"There is no sound pack called {choice}. The packs are {listing}.")
                return
            new = found
        saved = self.frame.set_sound_choices(sound_pack=new)
        self.say(f"Sound pack: {shown(new)}.{self.off_note()}" + ("" if saved else NOT_SAVED))
        sample = next((e for e in EVENTS if sounds.pack_file(new, e)), "join")
        self.frame.play_sound(sample)

    # ---- one event -------------------------------------------------------------

    def describe(self, event: str) -> str:
        """What event plays, said in full, with why if it is not what was chosen."""
        settings = self.frame.settings
        chosen = dict(settings.event_sounds).get(event, "")
        choice = sounds.event_choice(event, settings.sound_pack, settings.event_sounds)
        if chosen == "":
            what = f"{SPOKEN[event]}: the sound pack's, {shown(choice)}."
        else:
            what = f"{SPOKEN[event]}: {shown(choice)}."
        if choice not in (STANDARD, OFF):
            if sounds.find_pack(choice) is None:
                what += (
                    f" There is no pack called {choice} in the sounds folder, so the standard sound plays."
                )
            elif sounds.pack_file(choice, event) is None:
                what += f" {choice} has no {event}.wav, so the standard sound plays."
        return what

    def choose_event(self, argument: str) -> None:
        """/sound lists every sound; /sound event says one; /sound event and a pack,
        standard, off, pack or next changes it."""
        words = argument.split(None, 1)
        if not words:
            self.say(
                " ".join(self.describe(e) for e in EVENTS)
                + " /sound join next, or F7, changes the join sound, and F8 the leave sound."
            )
            return
        event = EVENT_WORDS.get(words[0].lower())
        if event is None:
            self.say(
                "Usage: /sound, or /sound and one of message, mention, private, join, leave, connect or "
                "disconnect, then a pack's name, standard, off, pack or next."
            )
            return
        if len(words) == 1:
            self.say(self.describe(event) + self.off_note())
            self.frame.play_sound(event)
            return
        settings = self.frame.settings
        choice = words[1].strip()
        if choice.lower() == "next":
            # The sound pack's first, then every other sound, then off.
            pack = settings.sound_pack.casefold()
            others = [p for p in [STANDARD, *sounds.pack_names()] if p.casefold() != (pack or STANDARD)]
            options = ["", *others, OFF]
            chosen = dict(settings.event_sounds).get(event, "").casefold()
            places = [i for i, o in enumerate(options) if o.casefold() == chosen]
            new = options[(places[0] + 1) % len(options)] if places else options[1]
        elif choice.lower() in ("pack", "same"):
            new = ""
        elif choice.lower() in (STANDARD, OFF):
            new = choice.lower()
        else:
            found = sounds.find_pack(choice)
            if found is None:
                listing = ", ".join(["Standard", *sounds.pack_names()])
                self.say(f"There is no sound pack called {choice}. The packs are {listing}, and Off.")
                return
            new = found
        saved = self.frame.set_sound_choices(event_sounds=with_event_sound(settings.event_sounds, event, new))
        self.say(self.describe(event) + self.off_note() + ("" if saved else NOT_SAVED))
        self.frame.play_sound(event)
