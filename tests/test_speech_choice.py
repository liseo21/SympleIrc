"""Other screen readers, and braille (release 2.11): ui/speech.py's choices,
the Speech tab's Speak with, voice and speed, and braille. A pretend speech
library stands in for the real one, so nothing here really speaks."""

import sys
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

import wx

import support  # noqa: F401  (finds the program)

from simple_irc.settings.settings_store import DEFAULT_SETTINGS, SPEAK_WITH, clean_speech_choice
from simple_irc.ui import speech
from simple_irc.ui.settings_dialog import SettingsDialog
from test_window import WindowTestCase, press, settle


class PretendBackend:
    def __init__(self, name, engine=False):
        self.name = name
        self.features = SimpleNamespace(is_speech_engine=engine)
        self.voices = ["Zira", "David"] if engine else []
        self.voice = 0
        self.rate = 0.5
        self.said = []

    @property
    def voices_count(self):
        return len(self.voices)

    def get_voice_name(self, index):
        return self.voices[index]

    def speak(self, text, interrupt=False):
        self.said.append(("speak", text))

    def output(self, text, interrupt=False):
        self.said.append(("output", text))


class PretendContext:
    """Knows NVDA (the best one running) and SAPI. JAWS is not running."""

    def create_best(self):
        return PretendBackend("NVDA")

    def id_of(self, name):
        return name

    def create(self, name):
        if name == "JAWS":
            raise RuntimeError("JAWS is not running")
        return PretendBackend(name, engine=name in ("SAPI", "OneCore"))


class ChoiceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(speech, "PRISM_CONTEXT", PretendContext()))
        self.enterContext(mock.patch.object(speech, "SPEAKER", PretendBackend("NVDA")))

    def test_the_same_choices_everywhere(self):
        self.assertEqual(SPEAK_WITH, speech.CHOICE_KEYS)

    def test_checked_when_read(self):
        self.assertEqual(
            clean_speech_choice({"speak_with": "eloquence", "voice_name": 5, "voice_rate": 300}),
            {"speak_with": "auto", "voice_name": "", "voice_rate": 50},
        )
        self.assertEqual(
            clean_speech_choice({"speak_with": "sapi", "voice_name": " David ", "voice_rate": 80}),
            {"speak_with": "sapi", "voice_name": "David", "voice_rate": 80},
        )

    def test_a_windows_voice_with_its_voice_and_speed(self):
        told = speech.use(replace(DEFAULT_SETTINGS, speak_with="sapi", voice_name="David", voice_rate=80))
        self.assertEqual(told, "Speaking with SAPI.")
        speaker = speech.SPEAKER
        assert isinstance(speaker, PretendBackend)
        self.assertEqual((speaker.name, speaker.voice, speaker.rate), ("SAPI", 1, 0.8))

    def test_one_that_cannot_be_used(self):
        told = speech.use(replace(DEFAULT_SETTINGS, speak_with="jaws"))
        self.assertIn("JAWS could not be used (JAWS is not running), so speaking with NVDA", told)
        self.assertEqual(getattr(speech.SPEAKER, "name", None), "NVDA")

    def test_a_screen_reader_keeps_its_own_voice(self):
        speech.use(replace(DEFAULT_SETTINGS, speak_with="nvda", voice_name="David", voice_rate=90))
        self.assertEqual(getattr(speech.SPEAKER, "rate", None), 0.5)

    def test_braille(self):
        speaker = speech.SPEAKER
        assert isinstance(speaker, PretendBackend)
        speech.say("one", interrupt=False)
        speech.say("two", interrupt=False, braille=True)
        self.assertEqual(speaker.said, [("speak", "one"), ("output", "two")])

    def test_voices_listed(self):
        self.assertEqual(speech.voice_names("sapi"), ["Zira", "David"])
        self.assertEqual(speech.voice_names("nvda"), [])

    def test_no_speech_library(self):
        with mock.patch.object(speech, "PRISM_CONTEXT", None), mock.patch.object(speech, "SPEAKER", None):
            self.assertIn("Speech is not available", speech.use(DEFAULT_SETTINGS))
            speech.say("nothing", interrupt=False)  # does nothing, and does not fail


class SpeechTabTests(WindowTestCase):
    engine = "avspeech" if sys.platform == "darwin" else "sapi"

    def dialog(self, settings):
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        return dialog

    def test_voices_follow_the_choice(self):
        dialog = self.dialog(DEFAULT_SETTINGS)
        self.assertEqual(dialog.voice_choice.GetString(0), "The screen reader's own voice")
        dialog.speak_with.SetSelection([key for key, _, _ in dialog.speech_choices].index(self.engine))
        dialog.fill_voices()
        self.assertEqual(
            [dialog.voice_choice.GetString(i) for i in range(dialog.voice_choice.GetCount())],
            ["Its own default voice", "Zira", "David"],
        )
        dialog.voice_choice.SetSelection(2)
        dialog.rate_box.SetValue(65)
        got = dialog.get_settings()
        self.assertEqual((got.speak_with, got.voice_name, got.voice_rate), (self.engine, "David", 65))
        press(dialog.test_voice_button)
        self.assertEqual(self.previews, [(self.engine, "David", 65, "This is how new messages will sound.")])

    def test_changing_it_switches_speech(self):
        def choose_sapi(dialog):
            if isinstance(dialog, SettingsDialog):
                keys = [key for key, _, _ in dialog.speech_choices]
                dialog.speak_with.SetSelection(keys.index(self.engine))
                dialog.fill_voices()
                return wx.ID_OK
            return wx.ID_CANCEL

        with mock.patch.object(self, "show_modal", side_effect=choose_sapi):
            self.frame.open_settings()
        settle()
        self.assertEqual(getattr(self, "speech_used", []), [self.engine])
        self.assertIn(f"Speaking with {self.engine}.", self.speaker.spoken)

    def test_nothing_changed_nothing_switched(self):
        with mock.patch.object(self, "show_modal", return_value=wx.ID_OK):
            self.frame.open_settings()
        self.assertEqual(getattr(self, "speech_used", []), [])


class BrailleTests(WindowTestCase):
    settings_changes = {"braille": True}

    def test_new_messages_go_to_braille(self):
        self.frame.add_message("hello braille", speak=True)
        settle()
        self.assertIn("hello braille", getattr(self.speaker, "brailled", []))


if __name__ == "__main__":
    unittest.main()
