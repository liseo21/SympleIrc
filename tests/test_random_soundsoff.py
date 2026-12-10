"""Releases 3.87 and 3.88: /random, and /soundsoff for a while."""

from dataclasses import replace
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.ui import random_soundsoff, sounds
from test_window import WindowTestCase


class RandomTests(WindowTestCase):
    def test_never_you(self):
        conn = self.sign_in()
        conn.handle_line(":carol!c@h JOIN #test")
        others = [n for n in conn.members.nicks("#test") if n != conn.nick]
        for _ in range(20):
            self.frame.commands.handle("/random")
            said = self.speaker.spoken[-1]
            self.assertRegex(said, rf"^Picked \S+, out of {len(others)}\.$")
            self.assertIn(said.split()[1].rstrip(","), others)

    def test_no_channel(self):
        self.frame.commands.handle("/random")
        self.assertEqual(self.speaker.spoken[-1], "Go to a channel first.")


class SoundsOffTests(WindowTestCase):
    def test_off_for_a_while_and_back(self):
        frame = self.frame
        frame.settings = replace(frame.settings, sounds=True)
        found = mock.patch.object(sounds, "choose", return_value=Path("join.wav"))
        loud = mock.patch.object(sounds, "at_volume", side_effect=lambda path, _: path)
        with found, loud, mock.patch.object(sounds, "play_file") as play:
            frame.play_sound("join")
            self.assertTrue(play.called, "sounds play as before")
            play.reset_mock()
            with mock.patch.object(random_soundsoff.time, "time", return_value=1000.0):
                frame.commands.handle("/soundsoff")
            self.assertEqual(
                self.speaker.spoken[-1],
                "Sounds off for 30 minutes. Alt+Shift+O, or /soundsoff, brings them back now.",
            )
            self.assertEqual(frame.sounds_off_until, 1000.0 + 1800)
            frame.sounds_off_until = 10**12  # far ahead
            frame.play_sound("join")
            play.assert_not_called()
            frame.commands.handle("/soundsoff")
            self.assertEqual(self.speaker.spoken[-1], "Sounds are back on.")
            frame.play_sound("join")
            self.assertTrue(play.called)

    def test_a_time_given(self):
        self.frame.settings = replace(self.frame.settings, sounds=True)
        self.frame.commands.handle("/soundsoff 10m")
        self.assertTrue(self.speaker.spoken[-1].startswith("Sounds off for 10 minutes."))
        self.frame.commands.handle("/soundsoff soon")
        self.assertNotIn("Sounds off", self.speaker.spoken[-1])

    def test_already_off_in_settings(self):
        self.frame.settings = replace(self.frame.settings, sounds=False)
        self.frame.commands.handle("/soundsoff")
        self.assertEqual(self.speaker.spoken[-1], "Sounds are already off, on the Sounds tab of settings.")

    def test_key(self):
        self.assertIn(("Alt+Shift+O", "/soundsoff", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Alt+Shift+O"))
