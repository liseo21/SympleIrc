"""Speaking through the screen reader, using the Prism library.
If the library is missing, SPEAKER stays None and the client works without speech.

Release 2.11: which one speaks can be chosen on the Speech tab of settings,
"Speak with": automatic (as before: your screen reader if one is running,
otherwise a Windows voice), NVDA, JAWS, Narrator, ZoomText, System Access, or
a Windows voice (OneCore, or the older SAPI ones). With a Windows voice, the
voice itself and its speed can be chosen too. If the chosen one cannot be
used, for example JAWS is not running, automatic is used instead, and you
are told.

Braille: with "Also show what is said on the braille display" ticked, what
is said goes through the screen reader's output, which speaks it and shows
it on the braille display. A Windows voice has no braille, so it only speaks."""

from __future__ import annotations

import contextlib
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from prism import Backend, Context

    from simple_irc.settings.settings_store import Settings

# (setting, what you hear, Prism's name for it; None for its own best choice)
CHOICES: tuple[tuple[str, str, str | None], ...] = (
    ("auto", "Automatic: your screen reader if one is running, otherwise a Windows voice", None),
    ("nvda", "NVDA", "NVDA"),
    ("jaws", "JAWS", "JAWS"),
    ("narrator", "Narrator", "UIA"),
    ("zoomtext", "ZoomText", "ZoomText"),
    ("systemaccess", "System Access", "SystemAccess"),
    ("onecore", "A Windows voice (the newer ones)", "OneCore"),
    ("sapi", "A Windows voice (the older SAPI ones)", "SAPI"),
)
MAC_CHOICES = (
    ("auto", "Automatic: VoiceOver or a macOS voice", None),
    ("voiceover", "VoiceOver", "VoiceOver"),
    ("avspeech", "A macOS voice", "AVSpeech"),
)
CHOICES += MAC_CHOICES[1:]

CHOICE_KEYS = tuple(key for key, _, _ in CHOICES)
ENGINES = ("onecore", "sapi", "avspeech")
DEFAULT_RATE = 50  # 0 to 100; 50 is the voice's own speed

PRISM_CONTEXT: Context | None
SPEAKER: Backend | None  # None when the library is missing or nothing can speak
try:
    import prism

    PRISM_CONTEXT = prism.Context()
    SPEAKER = PRISM_CONTEXT.create_best()
except Exception as error:
    PRISM_CONTEXT = None
    SPEAKER = None
    SPEAK_ERROR = str(error)
else:
    SPEAK_ERROR = ""


def platform_choices(current: str) -> tuple[tuple[str, str, str | None], ...]:
    choices = MAC_CHOICES if sys.platform == "darwin" else CHOICES[:-2]
    if current in CHOICE_KEYS and current not in {key for key, _, _ in choices}:
        choices += ((current, f"{label_of(current)} (unavailable on this platform)", None),)
    return choices


def label_of(choice: str) -> str:
    return next((label for key, label, _ in CHOICES if key == choice), choice)


def create(choice: str) -> Backend:
    """A new speaker of the chosen kind. Raises if it cannot be used."""
    if PRISM_CONTEXT is None:
        raise RuntimeError(SPEAK_ERROR or "the speech library did not load")
    name = next((name for key, _, name in CHOICES if key == choice), None)
    if name is None:
        return PRISM_CONTEXT.create_best()
    return PRISM_CONTEXT.create(PRISM_CONTEXT.id_of(name))


def is_engine(backend: Backend) -> bool:
    try:
        return bool(backend.features.is_speech_engine)
    except Exception:
        return False


def voices_of(backend: Backend) -> list[str]:
    try:
        return [backend.get_voice_name(index) for index in range(backend.voices_count)]
    except Exception:
        return []


def set_voice(backend: Backend, voice: str, rate: int) -> None:
    """A Windows voice's own voice and speed. A screen reader keeps its own settings."""
    if not is_engine(backend):
        return
    names = voices_of(backend)
    if voice in names:
        with contextlib.suppress(Exception):
            backend.voice = names.index(voice)
    with contextlib.suppress(Exception):
        backend.rate = max(0, min(100, rate)) / 100


def use(settings: Settings) -> str:
    """Speak with what settings choose, from now on. Returns what you are told:
    which is speaking, or why the chosen one could not be used."""
    global SPEAKER
    if PRISM_CONTEXT is None:
        return "Speech is not available: " + SPEAK_ERROR
    choice = settings.speak_with
    try:
        backend = create(choice)
        told = f"Speaking with {backend.name}."
    except Exception as error:
        if choice == "auto":
            return f"Speech could not be started: {error}"
        try:
            backend = create("auto")
        except Exception as second:
            return f"Speech could not be started: {second}"
        told = f"{label_of(choice)} could not be used ({error}), so speaking with {backend.name}."
    set_voice(backend, settings.voice_name, settings.voice_rate)
    SPEAKER = backend
    return told


def voice_names(choice: str) -> list[str]:
    """The voices of a Windows voice choice, for the Speech tab. [] if there are none."""
    if choice not in ENGINES:
        return []
    try:
        return voices_of(create(choice))
    except Exception:
        return []


def preview(choice: str, voice: str, rate: int, text: str) -> str:
    """Say text with these choices, without changing what speaks. "" if it worked."""
    try:
        backend = create(choice)
        set_voice(backend, voice, rate)
        backend.speak(text, interrupt=True)
    except Exception as error:
        return f"{label_of(choice)} could not be used: {error}"
    return ""


# Release 3.29: Windows voices for one channel's messages, made once each.
CHANNEL_VOICES: dict[tuple[str, int], Backend] = {}


def all_voices() -> list[str]:
    """Every Windows voice, the newer ones first, each once."""
    names: list[str] = []
    for choice, _, _ in platform_choices("auto"):
        if choice not in ENGINES:
            continue
        names += [name for name in voice_names(choice) if name not in names]
    return names


def say_with(voice: str, rate: int, text: str) -> None:
    """Say text with a Windows voice of its own, not what speaks everything else.
    Raises if that voice cannot be used."""
    global LAST_SAID
    LAST_SAID = text
    backend = CHANNEL_VOICES.get((voice, rate))
    if backend is None:
        for choice, _, _ in platform_choices("auto"):
            if choice not in ENGINES:
                continue
            made = create(choice)
            if voice in voices_of(made):
                set_voice(made, voice, rate)
                backend = CHANNEL_VOICES[(voice, rate)] = made
                break
        else:
            raise RuntimeError(f"the voice {voice} was not found")
    backend.speak(text, interrupt=False)


LAST_SAID = ""  # the last thing said, for /sayagain (release 3.95)


def say(text: str, interrupt: bool, braille: bool = False) -> None:
    """Say text, and show it on the braille display too if asked. Raises on a
    speech error; does nothing if nothing can speak."""
    global LAST_SAID
    speaker = SPEAKER
    if speaker is None:
        return
    LAST_SAID = text
    if braille:
        speaker.output(text, interrupt=interrupt)
    else:
        speaker.speak(text, interrupt=interrupt)
