"""Releases 4.15 to 4.17: /pc, /flip and /wifi, in pc_flip_wifi.py. netsh is
never really run here: what it prints is made up."""

import unittest
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.pc_flip_wifi import GB, pc_text, size_words, up_words, wifi_text
from test_window import WindowTestCase, settle

CONNECTED = """
There is 1 interface on the system:

    Name                   : WiFi
    State                  : connected
    SSID                   : Home Net
    AP BSSID               : a6:1a:77:38:57:a8
    Signal                 : 84%
    Profile                : Home Net
"""
DISCONNECTED = """
There is 1 interface on the system:

    Name                   : WiFi
    State                  : disconnected
"""
NO_WIFI = "There is no wireless interface on the system.\r\n"
LOCATION = (
    "Network shell commands need location permission to access WLAN information. "
    "Turn on Location services on the Location page in Privacy & security settings.\r\n"
)
GERMAN = """
    Name                   : WLAN
    Status                 : Verbunden
    SSID                   : Zuhause
    BSSID                  : a6:1a:77:38:57:a8
    Signal                 : 71 %
"""


class WifiTests(unittest.TestCase):
    def test_texts(self):
        self.assertEqual(wifi_text(CONNECTED), "Connected to Home Net, signal 84 percent.")
        self.assertEqual(wifi_text(GERMAN), "Connected to Zuhause, signal 71 percent.")
        self.assertIn("You are not on Wi-Fi", wifi_text(DISCONNECTED))
        self.assertIn("You are not on Wi-Fi", wifi_text(NO_WIFI))
        self.assertIn("location turned on", wifi_text(LOCATION))


class PcTests(unittest.TestCase):
    def test_text(self):
        said = pc_text(3 * 86400 + 4 * 3600 + 100, (62, 16 * GB, 6 * GB), ("C", 476 * GB, 120 * GB))
        self.assertEqual(
            said,
            "On for 3 days and 4 hours, since it last started. Memory 62 percent used, of 16 GB. "
            "Drive C has 120 GB free, of 476 GB.",
        )
        self.assertEqual(pc_text(None, None, None), "Windows did not say about the computer.")

    def test_words(self):
        self.assertEqual(up_words(86400), "1 day")
        self.assertEqual(up_words(2 * 3600 + 5 * 60 + 10), "2 hours and 5 minutes")
        self.assertEqual(up_words(20), "1 minute")
        self.assertEqual(size_words(7.94 * GB), "7.9 GB")
        self.assertEqual(size_words(8 * GB), "8 GB")
        self.assertEqual(size_words(3724 * GB), "3.6 TB")
        self.assertEqual(size_words(3072 * GB), "3 TB")


class CommandTests(WindowTestCase):
    def test_pc(self):
        facts = (3600, (50, 8 * GB, 4 * GB), ("C", 100 * GB, 40 * GB))
        with mock.patch("simple_irc.ui.pc_flip_wifi.pc_facts", return_value=facts):
            self.frame.commands.handle("/pc")
        self.assertEqual(
            self.speaker.spoken[-1],
            "On for 1 hour, since it last started. Memory 50 percent used, of 8 GB. "
            "Drive C has 40 GB free, of 100 GB.",
        )

    def test_flip(self):
        with mock.patch("simple_irc.ui.pc_flip_wifi.random.choice", return_value="tails"):
            self.frame.commands.handle("/flip")
        self.assertEqual(self.speaker.spoken[-1], "Tails.")
        self.frame.commands.handle("/flip twice")
        self.assertIn("Usage: /flip", self.speaker.spoken[-1])
        conn = self.sign_in()
        with mock.patch("simple_irc.ui.pc_flip_wifi.random.choice", return_value="heads"):
            self.frame.commands.handle("/flip send")
        settle()
        self.assertIn("PRIVMSG #test :flipped a coin: heads", conn.sent)

    def test_wifi(self):
        with (
            mock.patch("simple_irc.ui.pc_flip_wifi.sys.platform", "win32"),
            mock.patch("simple_irc.ui.pc_flip_wifi.ask_netsh", return_value=CONNECTED),
        ):
            self.frame.commands.handle("/wifi")
        self.assertEqual(self.speaker.spoken[-1], "Connected to Home Net, signal 84 percent.")
        with (
            mock.patch("simple_irc.ui.pc_flip_wifi.sys.platform", "win32"),
            mock.patch("simple_irc.ui.pc_flip_wifi.ask_netsh", side_effect=OSError("netsh is missing")),
        ):
            self.frame.commands.handle("/wifi")
        self.assertEqual(self.speaker.spoken[-1], "Could not ask Windows about the Wi-Fi: netsh is missing")
