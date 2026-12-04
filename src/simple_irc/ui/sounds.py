"""Sounds. The short tones are made by this program and saved as WAV files, so
nothing needs downloading. winsound comes with Python on Windows."""

import contextlib
import math
import struct
import wave
from pathlib import Path

from simple_irc.settings.paths import data_folder

# Sounds. winsound comes with Python on Windows. Elsewhere there are no sounds.
try:
    import winsound
except ImportError:
    winsound = None


# Each sound is a list of (pitch in Hz, length in milliseconds). Pitch 0 is a pause.
SOUND_NOTES = {
    "message": [(660, 55)],  # one soft tick
    "mention": [(880, 90), (1175, 150)],  # two notes going up
    "private": [(880, 70), (0, 60), (880, 70), (0, 60), (1175, 90)],  # beep, beep, higher beep
    "join": [(523, 70), (659, 90)],  # small step up
    "leave": [(659, 70), (523, 90)],  # small step down
    "connect": [(392, 80), (523, 80), (659, 150)],  # rising, you are in
    "disconnect": [(523, 110), (392, 110), (262, 220)],  # falling, you are out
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


def play_file(path: Path) -> None:
    """Play a WAV file in the background. Does nothing where there is no winsound."""
    if winsound is None:
        return
    with contextlib.suppress(Exception):
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
