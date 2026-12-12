"""Sounds. The short tones are made by this program and saved as WAV files, so
nothing needs downloading. winsound comes with Python on Windows.

Sound packs (version 41): any folder inside the sounds folder is a pack, and a
WAV file in it named after an event (join.wav, leave.wav...) plays for that
event. What a pack does not have plays the standard sound. sound_choices.py
says which pack, or which sound, each event uses.

Release 1.11: a pack can be a zip file dropped in the sounds folder, unpacked
safely the first time packs are listed (unpack_zips); each pack can be played
quieter or louder (at_volume makes a copy of the file at that volume, kept in
the .volume folder); and the new events play what played for them before,
unless the pack has them or you choose otherwise."""

import contextlib
import hashlib
import math
import os
import shutil
import struct
import sys
import wave
import zipfile
import zlib
from array import array
from pathlib import Path

import wx.adv

from simple_irc.settings.paths import data_folder
from simple_irc.settings.sound_choices import FALLBACK, OFF, STANDARD, clean_choice

# Windows uses winsound. macOS keeps the current asynchronous wx sound alive.
try:
    import winsound
except ImportError:
    winsound = None

_current_sound: wx.adv.Sound | None = None


# Each sound is a list of (pitch in Hz, length in milliseconds). Pitch 0 is a pause.
SOUND_NOTES = {
    "message": [(660, 55)],  # one soft tick
    "mention": [(880, 90), (1175, 150)],  # two notes going up
    "private": [(880, 70), (0, 60), (880, 70), (0, 60), (1175, 90)],  # beep, beep, higher beep
    "join": [(523, 70), (659, 90)],  # small step up
    "leave": [(659, 70), (523, 90)],  # small step down
    "connect": [(392, 80), (523, 80), (659, 150)],  # rising, you are in
    "disconnect": [(523, 110), (392, 110), (262, 220)],  # falling, you are out
    "notify": [(784, 60), (0, 40), (988, 60), (0, 40), (784, 90)],  # a friend came or went
    # Release 1.11. These play only once you choose them, as other sounds played before.
    "sent": [(523, 40)],  # a soft low tick, your own message gone
    "notice": [(740, 60), (0, 40), (740, 60)],  # two level notes
    "invite": [(659, 80), (784, 80), (988, 120)],  # up, come in
    "kicked": [(392, 120), (311, 200)],  # down, and out
    "dcc": [(988, 60), (0, 50), (1319, 90)],  # something on offer
    # Release 3.9. These too play only once you choose them.
    "reply": [(784, 70), (1047, 70), (784, 110)],  # up and back: an answer
    "reaction": [(1175, 50), (1568, 80)],  # a quick bright pip
    # Release 3.75. This too plays only once you choose it.
    "action": [(587, 50), (740, 50), (587, 70)],  # a little turn: someone doing something
    # Release 5.0: someone started typing, with "a click and their name" ticked.
    "typing": [(1800, 14)],  # a very short high click
}


def sounds_folder() -> Path:
    return data_folder() / "sounds"


def write_tone_file(path: Path, notes: list[tuple[int, int]], volume: float = 0.3, rate: int = 44100) -> None:
    """Make a small WAV file out of plain tones."""
    frames = bytearray()
    fade = int(rate * 0.006)  # a very short fade so there are no clicks
    for pitch, milliseconds in notes:
        count = int(rate * milliseconds / 1000)
        for i in range(count):
            if pitch == 0:
                value = 0.0
            else:
                value = math.sin(2 * math.pi * pitch * i / rate) * volume
                if i < fade:
                    value *= i / fade
                elif i > count - fade:
                    value *= (count - i) / fade
            frames += struct.pack("<h", int(value * 32767))
        frames += struct.pack("<h", 0) * int(rate * 0.012)  # a tiny gap between notes
    with wave.open(str(path), "wb") as handle:  # older Pythons only take a str here
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))


def make_sound_files() -> dict[str, Path]:
    """Create any missing sound files and return {name: path}.
    Files that already exist are left alone, so you can swap in your own
    WAV files with the same names."""
    files: dict[str, Path] = {}
    folder = sounds_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError:
        return files
    for name, notes in SOUND_NOTES.items():
        path = folder / (name + ".wav")
        try:
            if not path.exists():
                write_tone_file(path, notes)
            files[name] = path
        except OSError:
            pass
    return files


MAX_PACKS = 200  # most packs listed


def pack_names() -> list[str]:
    """The sound packs: the folders inside the sounds folder, in alphabetical order.
    A folder called Standard or Off is left out, as those words mean something else.
    Zip files waiting in the folder are unpacked first."""
    unpack_zips()
    try:
        folders = [p.name for p in sounds_folder().iterdir() if p.is_dir()]
    except OSError:
        return []
    names = [n for n in folders if not n.startswith(".") and n.lower() not in (STANDARD, OFF)]
    return sorted(names, key=str.casefold)[:MAX_PACKS]


def find_pack(name: str) -> str | None:
    """A pack's folder name, matched without minding capitals, or None if there is none."""
    wanted = name.casefold()
    return next((n for n in pack_names() if n.casefold() == wanted), None)


def event_choice(event: str, pack: str, event_sounds: tuple[tuple[str, str], ...]) -> str:
    """What event plays: a pack's name, "standard" or "off"."""
    return dict(event_sounds).get(event) or pack or STANDARD


def pack_file(pack: str, event: str) -> Path | None:
    """The pack's own file for event, or None if the pack or the file is not there.
    Try the selected folder directly before looking for a case-insensitive match."""
    name = clean_choice(pack)
    if name is None or name in (STANDARD, OFF) or name.startswith("."):
        return None
    folder = sounds_folder() / name
    if sys.platform == "darwin" and not folder.is_dir():
        picker_name = find_pack(name)
        if picker_name is not None:
            folder = folder.with_name(picker_name)
    path = folder / (event + ".wav")
    return path if path.is_file() else None


def choose(
    event: str, pack: str, event_sounds: tuple[tuple[str, str], ...], standard: dict[str, Path]
) -> Path | None:
    """The file to play for event, or None for no sound. Looked up each time, so
    a file you swap in or out plays straight away."""
    explicit = dict(event_sounds).get(event)
    choice = explicit or pack or STANDARD
    if choice == OFF:
        return None
    if choice != STANDARD:
        found = pack_file(choice, event)
        if found is not None:
            return found
    if not explicit and event in FALLBACK:  # a 1.11 event: what played before
        before = FALLBACK[event]
        return choose(before, pack, event_sounds, standard) if before else None
    return standard.get(event)


def pack_of(path: Path) -> str:
    """Which pack a sound file is from: "standard" for the program's own."""
    return STANDARD if path.parent == sounds_folder() else path.parent.name


def available() -> bool:
    return sys.platform == "darwin" or winsound is not None


def play_file(path: Path) -> None:
    """Play a WAV file in the background."""
    global _current_sound
    with contextlib.suppress(Exception):
        if sys.platform == "darwin":
            sound = wx.adv.Sound(str(path))
            if sound.IsOk():
                wx.adv.Sound.Stop()
                _current_sound = sound
                sound.Play(wx.adv.SOUND_ASYNC)
        elif winsound is not None:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)


# ---- volume (release 1.11) ----------------------------------------------------------

VOLUME_FOLDER = ".volume"  # copies of sounds at another volume; the dot keeps it out of the packs
MAX_VOLUME_FILE = 8 * 1024 * 1024  # bytes: a longer sound plays at its own volume
MAX_VOLUME_COPIES = 300


def scaled(frames: bytes, width: int, percent: int) -> bytes | None:
    """frames at percent of their volume, or None if they are not 8 or 16 bit sound."""
    factor = percent / 100
    if width == 2:
        samples = array("h")
        samples.frombytes(frames[: len(frames) // 2 * 2])
        if sys.byteorder == "big":
            samples.byteswap()
        louder = array("h", (max(-32768, min(32767, int(v * factor))) for v in samples))
        if sys.byteorder == "big":
            louder.byteswap()
        return louder.tobytes()
    if width == 1:  # 8 bit sound is unsigned, with silence at 128
        return bytes(max(0, min(255, int((b - 128) * factor) + 128)) for b in frames)
    return None


def at_volume(path: Path, percent: int) -> Path:
    """path, or a copy of it at percent of its volume. The copy is made once and kept.
    Anything that cannot be changed (not a WAV file this can read) plays as it is."""
    if percent == 100:
        return path
    try:
        stat = path.stat()
        if stat.st_size > MAX_VOLUME_FILE:
            return path
        folder = sounds_folder() / VOLUME_FOLDER
        tag = hashlib.sha1(f"{path.resolve()}|{stat.st_mtime_ns}|{stat.st_size}".encode()).hexdigest()[:16]
        copy = folder / f"{tag}-{percent}.wav"
        if copy.is_file():
            return copy
        with wave.open(str(path), "rb") as source:
            params = source.getparams()
            frames = source.readframes(params.nframes)
        changed = scaled(frames, params.sampwidth, percent)
        if changed is None:
            return path
        folder.mkdir(parents=True, exist_ok=True)
        copies = sorted(folder.glob("*.wav"), key=lambda p: p.stat().st_mtime)
        for old in copies[: max(0, len(copies) - MAX_VOLUME_COPIES + 1)]:
            old.unlink(missing_ok=True)
        part = copy.with_suffix(".part")
        with wave.open(str(part), "wb") as target:
            target.setparams(params)
            target.writeframes(changed)
        os.replace(part, copy)
        return copy
    except (OSError, wave.Error, EOFError, ValueError):
        return path


# ---- packs as zip files (release 1.11) ----------------------------------------------

MAX_ZIPS = 20  # zip files looked at in one go
MAX_ZIP_FILES = 100  # sounds taken from one zip
MAX_ZIP_FILE = 5 * 1024 * 1024  # bytes of one sound
MAX_ZIP_TOTAL = 50 * 1024 * 1024  # bytes of one pack


FAILED_ZIPS: set[tuple[str, int, int]] = set()  # zips that could not be unpacked: not tried again


def unpack_zips() -> list[str]:
    """Unpack each zip file in the sounds folder into a pack named after it, if there is
    no pack of that name yet. Only WAV files are taken, each straight into the pack's
    folder: folders inside the zip, and any path, are ignored, so nothing is ever written
    outside it. Returns the packs made."""
    folder = sounds_folder()
    try:
        zips = sorted(p for p in folder.glob("*.zip") if p.is_file())[:MAX_ZIPS]
        if not zips:
            return []
        there = {p.name.casefold() for p in folder.iterdir()}
    except OSError:
        return []
    made: list[str] = []
    for zip_path in zips:
        name = clean_choice(zip_path.stem)
        if name is None or name in (STANDARD, OFF) or name.startswith(".") or name.casefold() in there:
            continue
        try:
            stat = zip_path.stat()
        except OSError:
            continue
        seen = (str(zip_path).casefold(), stat.st_size, stat.st_mtime_ns)
        if seen in FAILED_ZIPS:
            continue  # it could not be unpacked, and has not changed since
        if unpack_zip(zip_path, folder / name):
            made.append(name)
            there.add(name.casefold())
        elif len(FAILED_ZIPS) < MAX_ZIPS:
            FAILED_ZIPS.add(seen)
    return made


def zip_sounds(zip_path: Path) -> dict[str, bytes]:
    """The WAV files in a zip, by their name alone, within the limits."""
    found: dict[str, bytes] = {}
    names: set[str] = set()
    total = 0
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist()[:1000]:
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
            if not name.lower().endswith(".wav") or name.startswith(".") or clean_choice(name) != name:
                continue
            if name.casefold() in names or len(found) >= MAX_ZIP_FILES:
                continue
            if info.file_size > MAX_ZIP_FILE or total + info.file_size > MAX_ZIP_TOTAL:
                continue
            with archive.open(info) as member:
                data = member.read(MAX_ZIP_FILE + 1)
            if len(data) > MAX_ZIP_FILE or total + len(data) > MAX_ZIP_TOTAL:
                continue
            total += len(data)
            names.add(name.casefold())
            found[name] = data
    return found


def unpack_zip(zip_path: Path, target: Path) -> bool:
    try:
        found = zip_sounds(zip_path)
    except (OSError, zipfile.BadZipFile, zlib.error, RuntimeError, ValueError, NotImplementedError, EOFError):
        return False  # damaged, locked with a password, or packed in a way Python cannot read
    if not found:
        return False
    # Unpacked under another name first, so a half-unpacked pack is never used.
    part = target.with_name(".unpacking-" + target.name)
    try:
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir()
        for name, data in found.items():
            (part / name).write_bytes(data)
        part.rename(target)
    except OSError:
        shutil.rmtree(part, ignore_errors=True)
        return False
    return True
