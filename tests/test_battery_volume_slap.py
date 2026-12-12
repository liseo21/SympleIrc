"""Releases 4.12 to 4.14: /battery and /volume (battery_volume.py), and /slap (slap.py).
The computer's real volume is never changed: support.py puts in a pretend one."""

import sys
import unittest
from unittest import mock

import support

from simple_irc.ui import battery_volume
from simple_irc.ui.battery_volume import PowerStatus, battery_text
from simple_irc.ui.slap import slap_text
from test_window import WindowTestCase, settle


def status(ac=0, flag=0, percent=64, left=0xFFFFFFFF):
    found = PowerStatus()
    found.ACLineStatus, found.BatteryFlag, found.BatteryLifePercent, found.BatteryLifeTime = (
        ac,
        flag,
        percent,
        left,
    )
    return found


class BatteryTests(unittest.TestCase):
    def test_texts(self):
        self.assertEqual(battery_text(status(ac=1, flag=8)), "Battery 64 percent, charging.")
        self.assertEqual(battery_text(status(ac=1, flag=1, percent=100)), "Battery 100 percent, plugged in.")
        self.assertEqual(battery_text(status()), "Battery 64 percent, not plugged in.")
        self.assertEqual(
            battery_text(status(left=2 * 3600 + 300)),
            "Battery 64 percent, not plugged in, about 2 hours and 5 minutes left.",
        )
        self.assertEqual(
            battery_text(status(left=600)), "Battery 64 percent, not plugged in, about 10 minutes left."
        )
        self.assertEqual(
            battery_text(status(flag=128, percent=255)),
            "This computer has no battery: it runs on mains power.",
        )
        self.assertEqual(
            battery_text(status(flag=255, percent=255)),
            "This computer has no battery: it runs on mains power.",
        )
        system = "macOS" if sys.platform == "darwin" else "Windows"
        self.assertEqual(battery_text(None), f"{system} did not say about the battery.")

    @unittest.skipUnless(sys.platform == "win32", "asks Windows")
    def test_windows_answers(self):
        self.assertIsNotNone(battery_volume.power_status())  # reading only: nothing changes

    def test_guid(self):
        guid = battery_volume.GUID.of("A95664D2-9614-4F35-A746-DE8DB63617E6")
        self.assertEqual((guid.Data1, guid.Data2, guid.Data3), (0xA95664D2, 0x9614, 0x4F35))
        self.assertEqual(bytes(guid.Data4), bytes.fromhex("A746DE8DB63617E6"))


class VolumeTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        support.PretendVolume.level, support.PretendVolume.muted = 50, False

    def test_say_set_up_down_and_mute(self):
        say = lambda: self.speaker.spoken[-1]  # noqa: E731
        self.frame.commands.handle("/volume")
        self.assertEqual(say(), "The computer's volume is 50.")
        self.frame.commands.handle("/volume 40")
        self.assertEqual(say(), "The computer's volume is 40.")
        self.frame.commands.handle("/volume up")
        self.assertEqual(support.PretendVolume.level, 50)
        self.frame.commands.handle("/volume down")
        self.frame.commands.handle("/volume down")
        self.assertEqual(say(), "The computer's volume is 30.")
        self.frame.commands.handle("/volume mute")
        self.assertEqual(say(), "The computer's sound is off.")
        self.frame.commands.handle("/volume")
        self.assertEqual(say(), "The computer's volume is 30, and muted.")
        self.frame.commands.handle("/volume mute")
        self.assertEqual(say(), "Sound back on, at 30.")
        for wrong in ("/volume 150", "/volume loud", "/volume -5"):
            self.frame.commands.handle(wrong)
            self.assertIn("Usage: /volume", say())

    def test_a_problem_is_said(self):
        class Broken:
            def __enter__(self):
                raise OSError("no speakers or headphones are set up")

            def __exit__(self, *details):
                pass

        with mock.patch("simple_irc.ui.battery_volume.Volume", Broken):
            self.frame.commands.handle("/volume")
        self.assertEqual(
            self.speaker.spoken[-1],
            "Could not reach the computer's volume: no speakers or headphones are set up",
        )

    def test_the_real_volume_is_kept_out_of_tests(self):
        self.assertIs(battery_volume.Volume, support.PretendVolume)
        self.assertIsNot(support.REAL_VOLUME, support.PretendVolume)

    def test_battery_command(self):
        with mock.patch("simple_irc.ui.battery_volume.power_status", return_value=status(ac=1, flag=8)):
            self.frame.commands.handle("/battery")
        self.assertEqual(self.speaker.spoken[-1], "Battery 64 percent, charging.")


class SlapTests(WindowTestCase):
    def test_text(self):
        self.assertEqual(slap_text("bob"), "slaps bob around a bit with a large trout")
        self.assertEqual(slap_text("bob", "hugs"), "hugs bob")
        self.assertEqual(slap_text("bob", "throws a pillow at {nick}"), "throws a pillow at bob")

    def test_sends_an_action(self):
        conn = self.sign_in()
        self.frame.commands.handle("/slap bob")
        settle()
        self.assertIn("PRIVMSG #test :\x01ACTION slaps bob around a bit with a large trout\x01", conn.sent)
        self.assertTrue(any("* Apple slaps bob around" in line for line in self.lines()))

    def test_words(self):
        self.frame.commands.handle("/slap words")
        self.assertIn("/slap bob says: slaps bob around a bit with a large trout.", self.speaker.spoken[-1])
        self.frame.commands.handle("/slap words gives {nick} a cookie")
        self.assertEqual(self.speaker.spoken[-1], "/slap bob will say: gives bob a cookie.")
        conn = self.sign_in()
        self.frame.commands.handle("/slap carol")
        self.assertIn("PRIVMSG #test :\x01ACTION gives carol a cookie\x01", conn.sent)
        self.frame.commands.handle("/slap words off")
        self.assertEqual(self.frame.settings.slap_words, "")

    def test_usage_and_no_channel(self):
        self.frame.commands.handle("/slap bob")
        self.assertEqual(self.speaker.spoken[-1], "You are not in a channel.")
        self.frame.commands.handle("/slap")
        self.assertIn("Usage: /slap", self.speaker.spoken[-1])
        self.frame.commands.handle("/slap bob carol")
        self.assertIn("Usage: /slap", self.speaker.spoken[-1])
