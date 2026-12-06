"""Sound packs, second version (release 1.11): the new events and what they fall
back to, a volume for each pack, sounds for each channel, hearing sounds on the
Sounds tab, and packs as zip files."""

import os
import tempfile
import unittest
import wave
import zipfile
from array import array
from dataclasses import replace
from pathlib import Path
from unittest import mock

import support

from simple_irc.settings.key_bindings import DEFAULT_KEYS
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.settings.sound_choices import (
    EVENTS,
    clean_pack_volumes,
    clean_place_sounds,
    place_sound,
    volume_of,
    with_pack_volume,
    with_place_sound,
)
from simple_irc.ui import sounds
from simple_irc.ui.settings_dialog import SettingsDialog
from test_sound_packs import make_pack
from test_window import WindowTestCase, settle


class FolderTestCase(unittest.TestCase):
    def setUp(self):
        base = tempfile.mkdtemp(prefix="sounds-", dir=support.TEST_APPDATA)
        self.enterContext(mock.patch.dict(os.environ, {"APPDATA": base}))
        self.standard = {event: Path(f"standard/{event}.wav") for event in EVENTS}


class FallbackTests(FolderTestCase):
    def test_new_sounds_play_what_played_before(self):
        self.assertEqual(sounds.choose("notice", "", (), self.standard), self.standard["message"])
        self.assertEqual(sounds.choose("invite", "", (), self.standard), self.standard["private"])
        self.assertEqual(sounds.choose("kicked", "", (), self.standard), self.standard["disconnect"])
        self.assertEqual(sounds.choose("dcc", "", (), self.standard), self.standard["private"])
        self.assertIsNone(sounds.choose("sent", "", (), self.standard), "nothing played for it before")

    def test_choosing_one_plays_its_own(self):
        chosen = (("sent", "standard"), ("notice", "standard"))
        self.assertEqual(sounds.choose("sent", "", chosen, self.standard), self.standard["sent"])
        self.assertEqual(sounds.choose("notice", "", chosen, self.standard), self.standard["notice"])
        self.assertIsNone(sounds.choose("notice", "", (("notice", "off"),), self.standard))

    def test_a_pack_with_its_own(self):
        birds = make_pack("Birds", "notice", "message")
        self.assertEqual(sounds.choose("notice", "Birds", (), self.standard), birds / "notice.wav")
        self.assertEqual(sounds.choose("invite", "Birds", (), self.standard), self.standard["private"])
        (birds / "notice.wav").unlink()
        self.assertEqual(sounds.choose("notice", "Birds", (), self.standard), birds / "message.wav")

    def test_which_pack_a_file_is_from(self):
        birds = make_pack("Birds", "join")
        self.assertEqual(sounds.pack_of(birds / "join.wav"), "Birds")
        self.assertEqual(sounds.pack_of(sounds.sounds_folder() / "join.wav"), "standard")


class ChoiceTests(unittest.TestCase):
    def test_volumes(self):
        raw = [
            ["Birds", 50],
            ["standard", 150],
            ["x", 5],
            ["y", 300],
            ["../z", 50],
            ["w", True],
            "junk",
            ["v", 100],
        ]
        self.assertEqual(clean_pack_volumes(raw), (("Birds", 50), ("standard", 150)))
        self.assertEqual(clean_pack_volumes("nope"), ())
        volumes = with_pack_volume((), "", 70)
        self.assertEqual(volumes, (("standard", 70),))
        self.assertEqual(volume_of(volumes, ""), 70)
        self.assertEqual(volume_of(volumes, "birds"), 100)
        self.assertEqual(with_pack_volume(volumes, "standard", 100), (), "100 is not kept")
        self.assertEqual(with_pack_volume((), "Birds", 999), (("Birds", 200),))

    def test_channels(self):
        raw = [["m1", "#Busy", "quiet"], ["m1", "#a", "all"], ["m1", "#b", "loud"], ["m1", "", "off"], 5]
        self.assertEqual(clean_place_sounds(raw), (("m1", "#busy", "quiet"),))
        chosen = with_place_sound((), "m1", "#Python", "mentions")
        self.assertEqual(place_sound(chosen, "m1", "#PYTHON"), "mentions")
        self.assertEqual(place_sound(chosen, "m2", "#python"), "all")
        self.assertEqual(with_place_sound(chosen, "m1", "#python", "all"), ())


def tone(path, width=2):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(width)
        handle.setframerate(8000)
        if width == 2:
            handle.writeframes(array("h", [10000, -10000, 30000, -30000]).tobytes())
        else:
            handle.writeframes(bytes([228, 28, 128]))


def frames(path):
    with wave.open(str(path), "rb") as handle:
        return handle.readframes(handle.getnframes())


class VolumeTests(FolderTestCase):
    def setUp(self):
        super().setUp()
        self.path = make_pack("Birds") / "join.wav"
        tone(self.path)

    def test_quieter_and_louder(self):
        half = sounds.at_volume(self.path, 50)
        self.assertNotEqual(half, self.path)
        self.assertEqual(half.parent.name, ".volume")
        self.assertEqual(list(array("h", frames(half))), [5000, -5000, 15000, -15000])
        loud = sounds.at_volume(self.path, 200)
        self.assertEqual(
            list(array("h", frames(loud))), [20000, -20000, 32767, -32768], "clipped, not wrapped"
        )
        self.assertEqual(sounds.at_volume(self.path, 50), half, "made once, then kept")

    def test_8_bit_sound(self):
        tone(self.path, width=1)
        self.assertEqual(frames(sounds.at_volume(self.path, 50)), bytes([178, 78, 128]))

    def test_what_cannot_change_plays_as_it_is(self):
        self.assertEqual(sounds.at_volume(self.path, 100), self.path)
        self.path.write_bytes(b"RIFF")
        self.assertEqual(sounds.at_volume(self.path, 50), self.path)
        missing = self.path.with_name("gone.wav")
        self.assertEqual(sounds.at_volume(missing, 50), missing)

    def test_the_volume_folder_is_not_a_pack(self):
        sounds.at_volume(self.path, 50)
        self.assertEqual(sounds.pack_names(), ["Birds"])


class ZipTests(FolderTestCase):
    def setUp(self):
        super().setUp()
        self.folder = sounds.sounds_folder()
        self.folder.mkdir(parents=True, exist_ok=True)

    def make_zip(self, name, members):
        path = self.folder / name
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in members.items():
                archive.writestr(member, data)
        return path

    def test_unpacked_safely(self):
        self.make_zip(
            "Birds.zip",
            {
                "Birds/join.wav": b"j",
                "../../leave.wav": b"l",
                "C:/Windows/mention.wav": b"m",
                "notes.txt": b"n",
                ".hidden.wav": b"h",
                "sub/join.wav": b"second join",
            },
        )
        self.assertEqual(sounds.unpack_zips(), ["Birds"])
        pack = self.folder / "Birds"
        self.assertEqual(sorted(p.name for p in pack.iterdir()), ["join.wav", "leave.wav", "mention.wav"])
        self.assertEqual((pack / "join.wav").read_bytes(), b"j", "the first of two with one name")
        self.assertFalse((self.folder / "leave.wav").exists())
        self.assertFalse((self.folder.parent / "leave.wav").exists())
        self.assertEqual(sounds.pack_names(), ["Birds"])
        self.assertEqual(sounds.unpack_zips(), [], "only once")

    def test_a_pack_that_is_there_is_left_alone(self):
        make_pack("Birds", "join")
        self.make_zip("birds.zip", {"leave.wav": b"l"})
        self.assertEqual(sounds.unpack_zips(), [])
        self.assertFalse((self.folder / "Birds" / "leave.wav").exists())

    def test_what_is_not_unpacked(self):
        self.make_zip("Standard.zip", {"join.wav": b"j"})
        self.make_zip("Nothing.zip", {"readme.txt": b"r"})
        (self.folder / "Broken.zip").write_bytes(b"not a zip at all")
        self.assertEqual(sounds.unpack_zips(), [])
        self.assertEqual(sounds.pack_names(), [])

    def test_too_big(self):
        self.make_zip("Big.zip", {"join.wav": b"x" * 50, "leave.wav": b"y" * 5})
        with mock.patch.object(sounds, "MAX_ZIP_FILE", 10):
            self.assertEqual(sounds.unpack_zips(), ["Big"])
        self.assertEqual([p.name for p in (self.folder / "Big").iterdir()], ["leave.wav"])


class CommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.frame.settings = replace(self.frame.settings, sounds=True)
        self.played: list[str] = []
        self.enterContext(
            mock.patch.object(sounds, "at_volume", lambda path, percent: Path(f"{path}@{percent}"))
        )
        self.enterContext(mock.patch.object(sounds, "play_file", lambda path: self.played.append(str(path))))
        self.frame.sound_files = {event: Path(f"standard/{event}.wav") for event in EVENTS}

    def typed(self, text):
        self.frame.commands.handle(text)
        settle()
        return self.speaker.spoken[-1]

    def test_the_pack_volume(self):
        self.assertIn("Standard plays at 100 percent", self.typed("/soundvolume"))
        self.assertEqual(self.typed("/soundvolume down"), "Standard volume: 90 percent.")
        self.assertEqual(self.saved[-1].pack_volumes, (("standard", 90),))
        self.assertTrue(self.played[-1].endswith("@90"), "it plays at the new volume")
        self.typed("/soundvolume 10")
        self.assertEqual(self.typed("/soundvolume down"), "Standard is as quiet as it goes, 10 percent.")
        self.assertIn("Usage", self.typed("/soundvolume 300"))
        self.typed("/soundvolume 100")
        self.assertEqual(self.frame.settings.pack_volumes, ())

    def test_each_pack_has_its_own(self):
        birds = make_pack("Birds", "join")
        self.typed("/soundpack Birds")
        self.typed("/soundvolume 50")
        self.played.clear()
        self.frame.play_sound("join")
        self.frame.play_sound("leave")  # Birds has none, so the standard sound, at its own volume
        self.assertEqual(self.played, [f"{birds / 'join.wav'}@50", f"{Path('standard/leave.wav')}@100"])

    def test_sounds_in_one_channel(self):
        conn = self.sign_in()
        self.assertIn("Every sound plays in #test.", self.typed("/channelsound"))
        self.assertIn("play at half the volume", self.typed("/channelsound next"))
        self.played.clear()
        conn.handle_line(":bob!u@h PRIVMSG #test :just chatting")
        settle()
        self.assertEqual(self.played, [f"{Path('standard/message.wav')}@50"])
        self.typed("/channelsound mentions")
        self.played.clear()
        conn.handle_line(":bob!u@h PRIVMSG #test :just chatting")
        conn.handle_line(":bob!u@h PRIVMSG #test :hello Apple")
        settle()
        self.assertEqual(self.played, [f"{Path('standard/mention.wav')}@100"])
        self.typed("/channelsound off")
        self.played.clear()
        conn.handle_line(":bob!u@h PRIVMSG #test :hello Apple")
        conn.handle_line(":bob!u@h PRIVMSG #other :elsewhere")
        settle()
        self.assertEqual(self.played, [f"{Path('standard/message.wav')}@100"], "only #test is silent")
        self.assertEqual(self.frame.settings.place_sounds, (("loc1", "#test", "off"),))
        self.assertIn("Usage", self.typed("/channelsound loud"))

    def test_saying_the_new_sounds(self):
        self.assertEqual(self.typed("/sound notice"), "Notice sound: the same as the message sound.")
        self.assertEqual(
            self.typed("/sound own"), "Your own message sound: none. /sound sent standard chooses one."
        )
        make_pack("Birds", "join")
        self.typed("/soundpack Birds")
        self.assertEqual(
            self.typed("/sound invite"),
            "Invite sound: the same as the private message sound, as Birds has no invite.wav.",
        )
        self.assertEqual(self.typed("/sound kick standard"), "Sound when you are kicked: Standard.")

    def test_a_notice_plays_the_message_sound(self):
        conn = self.sign_in()
        self.played.clear()
        conn.handle_line(":NickServ!s@services NOTICE Apple :hello")
        settle()
        self.assertEqual(self.played, [f"{Path('standard/message.wav')}@100"])

    def test_a_zip_is_said_when_looking_at_the_packs(self):
        folder = sounds.sounds_folder()
        folder.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(folder / "Retro.zip", "w") as archive:
            archive.writestr("join.wav", b"j")
        self.frame.commands.handle("/soundpack")
        settle()
        self.assertTrue(any("Unpacked from zip files: Retro." in s for s in self.speaker.spoken))
        self.assertIn("The packs are Standard, Retro", self.speaker.spoken[-1])

    def test_the_keys(self):
        for key in (("Ctrl+F6", "/channelsound next", ""), ("Ctrl+F7", "/soundvolume down", "")):
            self.assertIn(key, DEFAULT_KEYS)
        self.assertIn(("Ctrl+F8", "/soundvolume up", ""), DEFAULT_KEYS)


class SoundsTabTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.played: list[str] = []
        self.enterContext(mock.patch.object(sounds, "play_file", lambda path: self.played.append(str(path))))

    def test_hearing_each_sound(self):
        birds = make_pack("Birds", "join", "leave")
        settings = replace(DEFAULT_SETTINGS, sound_pack="Birds", sounds=False)
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        self.assertEqual(self.played, [], "nothing plays until you move")
        self.assertEqual(dialog.event_list.GetCount(), len(EVENTS))
        dialog.event_list.SetSelection(EVENTS.index("join"))
        dialog.on_event_moved(None)
        self.assertEqual(self.played, [str(birds / "join.wav")], "plays even with sounds off")
        dialog.event_list.SetSelection(EVENTS.index("connect"))
        dialog.on_event_moved(None)
        self.assertEqual(Path(self.played[-1]).name, "connect.wav", "the standard sound, as Birds has none")

    def test_the_volume_box(self):
        make_pack("Birds", "join")
        settings = replace(DEFAULT_SETTINGS, sound_pack="Birds", pack_volumes=(("standard", 60),))
        dialog = SettingsDialog(None, settings)  # pyright: ignore[reportArgumentType]
        self.addCleanup(dialog.Destroy)
        self.assertEqual(dialog.volume_box.GetValue(), 100)
        dialog.volume_box.SetValue(40)
        dialog.on_volume(None)
        dialog.pack_choice.SetSelection(0)
        dialog.on_pack_chosen(None)
        self.assertEqual(dialog.volume_box.GetValue(), 60, "Standard's own volume")
        self.assertEqual(dialog.get_settings().pack_volumes, (("standard", 60), ("Birds", 40)))
        self.assertEqual(dialog.get_settings().sound_pack, "")


if __name__ == "__main__":
    unittest.main()
