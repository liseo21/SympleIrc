"""Releases 4.22 to 4.24: /countdown, /moon and /morse, in countdown_moon_morse.py.
Nothing beeps aloud here: support keeps the beeps in support.BEEPS."""

import unittest
from datetime import UTC, datetime
from unittest import mock

import support

from simple_irc.ui.countdown_moon_morse import DOT, PITCH, moon_text, to_morse, tones
from test_window import WindowTestCase


class CountdownTests(WindowTestCase):
    def tearDown(self):
        self.frame.countdown.stop()
        super().tearDown()

    def test_counts_down_then_go(self):
        countdown = self.frame.countdown
        with mock.patch.object(self.frame, "play_sound") as sound:
            self.frame.commands.handle("/countdown 3")
            heard = [self.speaker.spoken[-1]]
            while countdown.running:
                countdown.timer.Stop()  # pyright: ignore[reportOptionalMemberAccess]
                countdown.tick()
                heard.append(self.speaker.spoken[-1])
        self.assertEqual(heard, ["3", "2", "1", "Go!"])
        sound.assert_called_once_with("notify")

    def test_stop_and_usage(self):
        self.frame.commands.handle("/countdown")
        self.assertEqual(self.speaker.spoken[-1], "10")
        self.frame.commands.handle("/countdown stop")
        self.assertEqual(self.speaker.spoken[-1], "Countdown stopped.")
        self.frame.commands.handle("/countdown stop")
        self.assertEqual(self.speaker.spoken[-1], "No countdown is running.")
        for wrong in ("/countdown 61", "/countdown 0", "/countdown soon"):
            self.frame.commands.handle(wrong)
            self.assertTrue(self.speaker.spoken[-1].startswith("Usage: /countdown"), wrong)


class MoonTests(unittest.TestCase):
    def test_known_moons(self):
        # The full moon of 24 December 2026, and the new moon of 9 December 2026.
        self.assertEqual(
            moon_text(datetime(2026, 12, 24, 1, 28, tzinfo=UTC)),
            "Full moon, 100 percent lit. New moon in 15 days.",
        )
        self.assertTrue(
            moon_text(datetime(2026, 12, 9, 1, 0, tzinfo=UTC)).startswith("New moon, 0 percent lit. Full")
        )
        self.assertEqual(
            moon_text(datetime(2026, 12, 31, 20, 0, tzinfo=UTC)),
            "Last quarter, 47 percent lit. New moon in 7 days.",
        )

    def test_never_the_same_moon_next(self):
        said = moon_text(datetime(2027, 1, 7, 20, 0, tzinfo=UTC))  # just before a new moon
        self.assertTrue(said.startswith("New moon"))
        self.assertIn("Full moon in", said)


class MoonCommandTests(WindowTestCase):
    def test_command(self):
        self.frame.commands.handle("/moon")
        self.assertIn("percent lit.", self.speaker.spoken[-1])


class MorseTests(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(to_morse("SOS"), ["...", "---", "..."])
        self.assertEqual(to_morse("hi there!"), ["....", "..", " ", "-", "....", ".", ".-.", ".", "-.-.--"])
        self.assertEqual(to_morse("§§"), [])

    def test_tones(self):
        self.assertEqual(
            tones(["..", " ", "-"]),
            [
                (PITCH, DOT),
                (0, DOT),
                (PITCH, DOT),
                (0, DOT * 3),
                (0, DOT * 4),  # with the 3 before it, 7 dots between words
                (PITCH, DOT * 3),
            ],
        )


class MorseCommandTests(WindowTestCase):
    def test_plays_in_the_background(self):
        support.BEEPS.clear()
        with mock.patch("simple_irc.ui.countdown_moon_morse.sys.platform", "win32"):
            self.frame.commands.handle("/morse e")
        thread = self.frame.morse.thread
        assert thread is not None
        thread.join(2)
        self.assertEqual(support.BEEPS, [(PITCH, DOT)])

    def test_stop_usage_and_nothing_to_play(self):
        self.frame.commands.handle("/morse")
        self.assertTrue(self.speaker.spoken[-1].startswith("Usage: /morse"))
        self.frame.commands.handle("/morse stop")
        self.assertEqual(self.speaker.spoken[-1], "No Morse is playing.")
        with mock.patch("simple_irc.ui.countdown_moon_morse.sys.platform", "win32"):
            self.frame.commands.handle("/morse §§")
        self.assertIn("Nothing there has a Morse code", self.speaker.spoken[-1])
        with mock.patch("simple_irc.ui.countdown_moon_morse.sys.platform", "linux"):
            self.frame.commands.handle("/morse hi")
        self.assertEqual(self.speaker.spoken[-1], "/morse needs Windows.")
