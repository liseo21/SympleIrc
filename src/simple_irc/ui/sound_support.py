"""Choosing sounds (version 41): /soundpack, /sound and /soundsfolder.

F6 goes to the next sound pack, F7 to the next join sound and F8 to the next
leave sound. Each change is said and saved, and the new sound plays so you hear
it straight away (unless sounds are off in settings).

Release 1.11: /soundvolume (Control+F7 quieter, Control+F8 louder) for the pack in
use, and /channelsound (Control+F6 goes through them) for the channel you are in:
every sound, quieter, only mentions, or none. Zip files in the sounds folder are
unpacked into packs, and said, when you look at the packs."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.paths import open_folder
from simple_irc.settings.sound_choices import (
    EVENT_WORDS,
    EVENTS,
    FALLBACK,
    MAX_VOLUME,
    MIN_VOLUME,
    OFF,
    SOUND_MODES,
    SPOKEN,
    STANDARD,
    VOLUME_STEP,
    place_sound,
    shown,
    volume_of,
    with_event_sound,
    with_pack_volume,
)
from simple_irc.ui import sounds

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

NOT_SAVED = " This could not be saved."
FILE_NAMES = ", ".join(event + ".wav" for event in EVENTS)
EVENT_LIST = ", ".join(EVENTS[:-1]) + " or " + EVENTS[-1]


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
        elif command == "soundvolume":
            self.volume(argument.strip())
        elif command == "channelsound":
            self.channel_sound(argument.strip())
        else:
            self.choose_event(argument.strip())

    def open_folder(self) -> None:
        sounds.make_sound_files()  # so the folder is there, with the standard sounds to copy
        folder = sounds.sounds_folder()
        try:
            open_folder(folder)
        except Exception:
            self.say(f"The sounds folder is {folder}")

    def off_note(self) -> str:
        return "" if self.frame.settings.sounds else " Sounds are off in settings, so nothing plays."

    # ---- the sound pack --------------------------------------------------------

    def choose_pack(self, choice: str) -> None:
        """/soundpack says the pack in use and lists them; /soundpack name, standard
        or next chooses one."""
        current = self.frame.settings.sound_pack
        made = sounds.unpack_zips()
        if made:
            self.say("Unpacked from zip files: " + ", ".join(made) + ".")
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
        if (
            chosen == ""
            and event in FALLBACK
            and (choice == STANDARD or sounds.pack_file(choice, event) is None)
        ):
            # A 1.11 sound the pack does not have: what played before plays.
            why = "" if choice == STANDARD else f", as {choice} has no {event}.wav"
            before = FALLBACK[event]
            if before:
                return f"{SPOKEN[event]}: the same as the {SPOKEN[before].lower()}{why}."
            return f"{SPOKEN[event]}: none{why}. /sound {event} standard chooses one."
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
                f"Usage: /sound, or /sound and one of {EVENT_LIST}, "
                "then a pack's name, standard, off, pack or next."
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

    # ---- the volume of the pack in use (release 1.11) ------------------------------------

    def volume(self, argument: str) -> None:
        """/soundvolume says the pack's volume; /soundvolume up, down or a number changes it."""
        settings = self.frame.settings
        pack = settings.sound_pack
        current = volume_of(settings.pack_volumes, pack)
        word = argument.lower().rstrip("%").strip()
        if not word:
            self.say(
                f"{shown(pack)} plays at {current} percent. /soundvolume up or down, or Control F8 and "
                f"Control F7, change it, or /soundvolume and a number from {MIN_VOLUME} to {MAX_VOLUME}."
            )
            return
        if word in ("up", "louder"):
            new = min(MAX_VOLUME, current + VOLUME_STEP)
        elif word in ("down", "quieter"):
            new = max(MIN_VOLUME, current - VOLUME_STEP)
        elif word.isdigit() and MIN_VOLUME <= int(word) <= MAX_VOLUME:
            new = int(word)
        else:
            self.say(
                "Usage: /soundvolume, /soundvolume up, /soundvolume down, "
                f"or a number from {MIN_VOLUME} to {MAX_VOLUME}."
            )
            return
        if new == current and word not in ("up", "louder", "down", "quieter"):
            self.say(f"{shown(pack)} volume: {new} percent.{self.off_note()}")
        elif new == current:
            end = "loud" if word in ("up", "louder") else "quiet"
            self.say(f"{shown(pack)} is as {end} as it goes, {current} percent.")
        else:
            saved = self.frame.set_sound_choices(
                pack_volumes=with_pack_volume(settings.pack_volumes, pack, new)
            )
            self.say(f"{shown(pack)} volume: {new} percent.{self.off_note()}" + ("" if saved else NOT_SAVED))
        self.frame.play_sound(
            next((e for e in EVENTS if sounds.pack_file(pack, e)), "message") if pack else "message"
        )

    # ---- sounds in one channel (release 1.11) --------------------------------------------

    def channel_sound(self, argument: str) -> None:
        """/channelsound all|quiet|mentions|off|next: how sounds play in the channel or
        conversation you are in. On its own it says which."""
        choice = argument.lower()
        if choice not in ("", "next", *SOUND_MODES):
            self.say("Usage: /channelsound all, quiet, mentions or off, or /channelsound next.")
            return
        conn = self.frame.servers.active
        place = conn.channel if conn is not None else None
        if conn is None or not place:
            self.say("You are not in a channel or conversation. Go to one first.")
            return
        what = {
            "all": f"Every sound plays in {place}.",
            "quiet": f"Sounds in {place} play at half the volume.",
            "mentions": f"In {place}, only the mention and private message sounds play.",
            "off": f"No sounds play in {place}.",
        }
        current = place_sound(self.frame.settings.place_sounds, conn.profile.id, place)
        if not choice:
            self.say(
                what[current] + " Change it with /channelsound all, quiet, mentions or off, or Control F6."
            )
            return
        if choice == "next":
            choice = SOUND_MODES[(SOUND_MODES.index(current) + 1) % len(SOUND_MODES)]
        saved = self.frame.set_place_sound(conn.profile.id, place, choice)
        self.say(what[choice] + self.off_note() + ("" if saved else NOT_SAVED))
