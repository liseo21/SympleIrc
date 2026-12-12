"""Sound packs, and choosing the sound for each event (version 41):
settings/sound_choices.py, the pack lookup in sounds.py, /soundpack, /sound,
/soundsfolder, F6, F7 and F8, and the settings window."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import wx

import support

from simple_irc.settings.settings_store import DEFAULT_SETTINGS, read_settings, save_settings, settings_path
from simple_irc.settings.sound_choices import (
    EVENTS,
    clean_choice,
    clean_event_sounds,
    clean_pack,
    with_event_sound,
)
from simple_irc.ui import sounds
from simple_irc.ui.settings_dialog import SettingsDialog
from test_window import WindowTestCase, settle


def make_pack(name, *events):
    folder = sounds.sounds_folder() / name
    folder.mkdir(parents=True, exist_ok=True)
    for event in events:
        (folder / (event + ".wav")).write_bytes(b"RIFF")
    return folder


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp(prefix="sounds-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": base}))
        self.standard = {event: Path(f"standard/{event}.wav") for event in EVENTS}


class ChoiceTextTests(unittest.TestCase):
    def test_names_that_can_be_packs(self):
        for raw, kept in (
            ("Birds", "Birds"),
            ("  Retro 2 ", "Retro 2"),
            ("OFF", "off"),
            ("Standard", "standard"),
        ):
            with self.subTest(raw):
                self.assertEqual(clean_choice(raw), kept)

    def test_names_that_cannot(self):
        # A pack is a folder in the sounds folder, never a path somewhere else.
        for raw in ("", "  ", ".", "..", "../x", "a\\b", "C:", "\\\\pc\\share", "a\x00", "x" * 101, 5, None):
            with self.subTest(raw):
                self.assertIsNone(clean_choice(raw))

    def test_the_pack_from_the_settings_file(self):
        self.assertEqual(clean_pack("Birds"), "Birds")
        for raw in ("standard", "off", "..", 7, None):
            self.assertEqual(clean_pack(raw), "")

    def test_event_choices_from_the_settings_file(self):
        raw = [["leave", "off"], ["join", "Birds"], ["nonsense", "x"], ["join", "Retro"], "junk", ["message"]]
        self.assertEqual(clean_event_sounds(raw), (("join", "Retro"), ("leave", "off")))
        self.assertEqual(clean_event_sounds([["join", "../x"]]), ())
        self.assertEqual(clean_event_sounds("nope"), ())

    def test_changing_one_event(self):
        choices = with_event_sound((), "leave", "off")
        choices = with_event_sound(choices, "join", "Birds")
        self.assertEqual(choices, (("join", "Birds"), ("leave", "off")))
        self.assertEqual(with_event_sound(choices, "join", ""), (("leave", "off"),), "back to the pack's")


class PackLookupTests(FolderTestCase):
    def test_no_packs(self):
        self.assertEqual(sounds.pack_names(), [])
        self.assertEqual(sounds.choose("join", "", (), self.standard), self.standard["join"])

    def test_packs_are_folders_in_order(self):
        make_pack("retro")
        make_pack("Birds")
        make_pack("Standard")  # the word means the program's own sounds
        make_pack("off")
        (sounds.sounds_folder() / "join.wav").write_bytes(b"RIFF")  # a file is not a pack
        self.assertEqual(sounds.pack_names(), ["Birds", "retro"])
        self.assertEqual(sounds.find_pack("BIRDS"), "Birds")
        self.assertIsNone(sounds.find_pack("..\\Birds"))

    def test_what_plays(self):
        birds = make_pack("Birds", "join", "message")
        make_pack("Retro", "leave")
        pack = "birds"  # capitals do not matter
        chosen = sounds.choose("join", pack, (), self.standard)
        assert chosen is not None
        self.assertTrue(chosen.samefile(birds / "join.wav"))
        self.assertEqual(
            sounds.choose("leave", pack, (), self.standard), self.standard["leave"], "Birds has none"
        )
        choices = (("join", "off"), ("leave", "Retro"), ("message", "standard"))
        self.assertIsNone(sounds.choose("join", pack, choices, self.standard))
        retro = sounds.sounds_folder() / "Retro"
        self.assertEqual(sounds.choose("leave", pack, choices, self.standard), retro / "leave.wav")
        self.assertEqual(sounds.choose("message", pack, choices, self.standard), self.standard["message"])
        self.assertEqual(
            sounds.choose("join", "Gone", (), self.standard), self.standard["join"], "pack deleted"
        )

    def test_swapping_a_file_works_straight_away(self):
        birds = make_pack("Birds")
        self.assertEqual(sounds.choose("join", "Birds", (), self.standard), self.standard["join"])
        (birds / "join.wav").write_bytes(b"RIFF")
        self.assertEqual(sounds.choose("join", "Birds", (), self.standard), birds / "join.wav")


class SavingTests(FolderTestCase):
    def test_saved_and_read_back(self):
        settings = replace(
            read_settings()[0], sound_pack="Birds", event_sounds=(("join", "off"), ("leave", "Retro"))
        )
        self.assertTrue(save_settings(settings))
        self.assertEqual(read_settings(), (settings, ""))

    def test_a_file_from_before_sound_packs(self):
        settings_path().parent.mkdir(parents=True, exist_ok=True)
        settings_path().write_text(json.dumps({"sounds": True}), encoding="utf-8")
        settings, _ = read_settings()
        self.assertEqual((settings.sound_pack, settings.event_sounds), ("", ()))


class SoundCommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.frame.settings = replace(self.frame.settings, sounds=True)
        self.played: list[str] = []
        self.enterContext(mock.patch.object(sounds, "play_file", lambda path: self.played.append(str(path))))
        self.frame.sound_files = {event: Path(f"standard/{event}.wav") for event in EVENTS}

    def typed(self, text):
        self.frame.commands.handle(text)
        settle()
        return self.speaker.spoken[-1]

    def press(self, key):
        found = [item_id for item_id, k in self.frame.shortcuts.keys.items() if k == key]
        self.assertEqual(len(found), 1, f"{key} is not a shortcut")
        self.frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, found[0]))
        settle()
        return self.speaker.spoken[-1]

    def test_no_packs_yet_says_how_to_make_one(self):
        said = self.typed("/soundpack")
        self.assertIn("no other sound packs yet", said)
        self.assertIn("join.wav", said)
        self.assertEqual(self.saved, [])

    def test_choosing_a_pack(self):
        make_pack("Birds", "join")
        make_pack("Retro", "leave")
        self.assertIn("The packs are Standard, Birds, Retro", self.typed("/soundpack"))
        self.assertEqual(self.typed("/soundpack retro"), "Sound pack: Retro.")
        self.assertEqual(self.saved[-1].sound_pack, "Retro")
        self.assertTrue(self.played[-1].endswith("leave.wav"), "a sound from the pack plays")
        self.assertIn("no sound pack called Gone", self.typed("/soundpack Gone"))
        self.assertEqual(self.typed("/soundpack standard"), "Sound pack: Standard.")

    def test_f6_goes_through_the_packs(self):
        make_pack("Birds", "join")
        make_pack("Retro", "leave")
        said = [self.press("F6") for _ in range(3)]
        self.assertEqual(said, ["Sound pack: Birds.", "Sound pack: Retro.", "Sound pack: Standard."])
        self.assertEqual(self.frame.settings.sound_pack, "")

    def test_f7_goes_through_the_join_sounds(self):
        make_pack("Birds", "join")
        make_pack("Retro")
        # The Standard pack is in use, so Standard is not offered twice.
        said = [self.press("F7") for _ in range(3)]
        self.assertEqual(
            said,
            [
                "Join sound: Birds.",
                "Join sound: Retro. Retro has no join.wav, so the standard sound plays.",
                "Join sound: Off.",
            ],
        )
        self.assertEqual(self.frame.settings.event_sounds, (("join", "off"),))
        self.played.clear()
        self.frame.play_sound("join")
        self.assertEqual(self.played, [], "off means no sound")
        self.assertEqual(self.press("F7"), "Join sound: the sound pack's, Standard.")
        self.assertEqual(self.frame.settings.event_sounds, ())

    def test_f8_is_for_leaving_and_skips_the_pack_in_use(self):
        make_pack("Birds", "leave")
        self.typed("/soundpack Birds")
        said = [self.press("F8") for _ in range(3)]
        self.assertEqual(
            said, ["Leave sound: Standard.", "Leave sound: Off.", "Leave sound: the sound pack's, Birds."]
        )

    def test_part_and_quit_mean_leaving(self):
        self.assertEqual(self.typed("/sound part off"), "Leave sound: Off.")
        self.assertEqual(self.typed("/sound quit standard"), "Leave sound: Standard.")
        self.assertEqual(self.typed("/sound leave pack"), "Leave sound: the sound pack's, Standard.")

    def test_a_chosen_sound_plays_for_the_real_event(self):
        birds = make_pack("Birds", "join")
        self.typed("/sound join birds")
        conn = self.sign_in()
        self.played.clear()
        conn.handle_line(":dave!u@h JOIN #test")
        settle()
        self.assertEqual(self.played, [str(birds / "join.wav")])
        self.played.clear()
        self.typed("/sound leave off")
        self.played.clear()
        conn.handle_line(":carol!u@h PART #test")
        settle()
        self.assertEqual(self.played, [])

    def test_listing_every_sound(self):
        self.typed("/sound join off")
        said = self.typed("/sound")
        for event in ("Message", "Mention", "Private message", "Join", "Leave", "Connect", "Disconnect"):
            self.assertIn(event + " sound:", said)
        self.assertIn("Join sound: Off.", said)

    def test_mistakes(self):
        self.assertIn("Usage", self.typed("/sound nonsense"))
        self.assertIn("no sound pack called ../x", self.typed("/sound join ../x"))
        self.assertEqual(self.saved, [])

    def test_with_sounds_off(self):
        self.frame.settings = replace(self.frame.settings, sounds=False)
        self.assertIn("Sounds are off in settings", self.typed("/sound join off"))
        self.assertEqual(self.played, [])

    def test_the_sounds_folder_opens(self):
        self.typed("/soundsfolder")
        self.assertEqual(self.opened, [str(sounds.sounds_folder())])


class SettingsWindowTests(WindowTestCase):
    def test_choosing_in_the_settings_window(self):
        make_pack("Birds", "join")
        settings = replace(DEFAULT_SETTINGS, event_sounds=(("message", "off"),))
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        self.assertEqual(dialog.pack_choice.GetItems(), ["Standard", "Birds"])
        self.assertEqual(dialog.event_list.GetString(0), "Message sound: Off")
        dialog.event_list.SetSelection(EVENTS.index("join"))
        dialog.on_event_moved(None)
        self.assertEqual(
            dialog.play_choice.GetItems(), ["Same as the sound pack", "Standard", "Birds", "Off"]
        )
        dialog.pack_choice.SetSelection(1)
        dialog.on_pack_chosen(None)
        dialog.play_choice.SetSelection(3)
        dialog.on_play_chosen(None)
        self.assertEqual(dialog.event_list.GetString(EVENTS.index("join")), "Join sound: Off")
        dialog.event_list.SetSelection(EVENTS.index("leave"))
        dialog.on_event_moved(None)
        dialog.play_choice.SetSelection(2)
        dialog.on_play_chosen(None)
        result = dialog.get_settings()
        self.assertEqual(result.sound_pack, "Birds")
        self.assertEqual(result.event_sounds, (("message", "off"), ("join", "off"), ("leave", "Birds")))


if __name__ == "__main__":
    unittest.main()
