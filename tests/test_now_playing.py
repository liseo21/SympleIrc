"""Release 3.99: what is playing (/nowplaying, /np, Alt+Shift+N), in now_playing.py.
Windows is never really asked: what its script prints is made up here."""

import subprocess
import time
import unittest
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui import now_playing
from simple_irc.ui.now_playing import Playing, app_name, choose, heard, parse, shared, site_for
from test_window import WindowTestCase, settle

YOUTUBE = (
    "S\tChrome\tPlaying\tGorilla Facts\tAnimal Channel\t\r\n"
    "W\tInbox - Mail\r\n"
    "W\t(3) Gorilla Facts - YouTube - Google Chrome\r\n"
)
SPOTIFY_PAUSED = "S\tSpotify.exe\tPaused\tBlue Song\tThe Band\tBlue Album\r\n"
BOTH = SPOTIFY_PAUSED + "S\tAppleInc.AppleMusicWin_nzyj5cx40ttqa!App\tPlaying\tRed Song\tSinger\tRed Song\r\n"


class ReadingTests(unittest.TestCase):
    def test_app_names(self):
        self.assertEqual(app_name("Spotify.exe"), "Spotify")
        self.assertEqual(app_name("AppleInc.AppleMusicWin_nzyj5cx40ttqa!App"), "Apple Music")
        self.assertEqual(app_name("iTunes.exe"), "iTunes")
        self.assertEqual(app_name("MSEdge"), "Edge")
        self.assertEqual(app_name("Chrome"), "Chrome")
        self.assertEqual(app_name("308046B0AF4A39CB"), "308046B0AF4A39CB")
        self.assertEqual(app_name("C:\\Tools\\Player.exe"), "Player")

    def test_youtube_in_chrome(self):
        playing = choose(parse(YOUTUBE))
        self.assertEqual(
            playing, Playing("Chrome", "Playing", "Gorilla Facts", "Animal Channel", "", "YouTube")
        )
        assert playing is not None
        self.assertEqual(heard(playing), "Playing on YouTube in Chrome: Gorilla Facts by Animal Channel.")
        self.assertEqual(shared(playing), "is listening to Gorilla Facts by Animal Channel on YouTube")

    def test_playing_beats_paused(self):
        playing = choose(parse(BOTH))
        assert playing is not None
        self.assertEqual(playing.app, "Apple Music")
        self.assertEqual(shared(playing), "is listening to Red Song by Singer on Apple Music")
        self.assertEqual(heard(playing), "Playing in Apple Music: Red Song by Singer.")  # album same as title

    def test_paused_with_album(self):
        playing = choose(parse(SPOTIFY_PAUSED))
        assert playing is not None
        self.assertEqual(heard(playing), "Paused in Spotify: Blue Song by The Band, from Blue Album.")

    def test_browser_without_a_known_site(self):
        playing = choose(parse("S\tMSEdge\tPlaying\tA Talk\t\t\r\nW\tSomething else - Edge\r\n"))
        assert playing is not None
        self.assertEqual(shared(playing), "is listening to A Talk")
        self.assertEqual(site_for("Mix", ["Mix - YouTube Music"]), "YouTube Music")

    def test_nothing(self):
        self.assertIsNone(choose(parse("")))
        self.assertIsNone(choose(parse("S\tChrome\tPlaying\t\t\t\r\n")))  # no title: nothing to say

    def test_powershell_failing(self):
        failed = subprocess.CompletedProcess([], 1, b"", b"line one\r\nAccess is denied.\r\n")
        with (
            mock.patch("simple_irc.ui.now_playing.subprocess.run", return_value=failed),
            self.assertRaisesRegex(OSError, "Access is denied"),
        ):
            now_playing.ask_windows()


def answered(text: str):
    """find_playing, answering at once with what the script printed."""

    def fake(then):
        then(choose(parse(text)), "")

    return mock.patch("simple_irc.ui.now_playing.find_playing", fake)


class CommandTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        windows = mock.patch("simple_irc.ui.now_playing.sys.platform", "win32")
        windows.start()
        self.addCleanup(windows.stop)

    def test_just_me_needs_no_channel(self):
        with answered(YOUTUBE):
            self.frame.commands.handle("/nowplaying me")
        self.assertEqual(
            self.speaker.spoken[-1], "Playing on YouTube in Chrome: Gorilla Facts by Animal Channel."
        )

    def test_sends_an_action(self):
        conn = self.sign_in()
        with answered(YOUTUBE):
            self.frame.commands.handle("/np")
        settle()
        self.assertIn(
            "PRIVMSG #test :\x01ACTION is listening to Gorilla Facts by Animal Channel on YouTube\x01",
            conn.sent,
        )
        self.assertTrue(any("* Apple is listening to Gorilla Facts" in line for line in self.lines()))

    def test_paused_sends_nothing(self):
        conn = self.sign_in()
        before = len(conn.sent)
        with answered(SPOTIFY_PAUSED):
            self.frame.commands.handle("/nowplaying")
        self.assertEqual(len(conn.sent), before)
        self.assertIn("Nothing is playing, so nothing was sent. Paused in Spotify", self.speaker.spoken[-1])
        with answered(""):
            self.frame.commands.handle("/nowplaying")
        self.assertEqual(self.speaker.spoken[-1], "Nothing is playing.")

    def test_not_in_a_channel_and_usage(self):
        self.frame.commands.handle("/nowplaying")
        self.assertIn("You are not in a channel. /nowplaying me", self.speaker.spoken[-1])
        self.frame.commands.handle("/nowplaying loud")
        self.assertIn("Usage: /nowplaying", self.speaker.spoken[-1])

    def test_a_problem_is_said(self):
        def fake(then):
            then(None, "PowerShell could not answer")

        with mock.patch("simple_irc.ui.now_playing.find_playing", fake):
            self.frame.commands.handle("/nowplaying me")
        self.assertEqual(
            self.speaker.spoken[-1], "Could not find out what is playing: PowerShell could not answer"
        )

    def test_asks_in_the_background(self):
        got = []
        with mock.patch("simple_irc.ui.now_playing.ask_windows", return_value=YOUTUBE):
            now_playing.find_playing(lambda playing, problem: got.append((playing, problem)))
            for _ in range(200):
                wx.GetApp().Yield(True)
                if got:
                    break
                time.sleep(0.01)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0][0].site, "YouTube")
        self.assertEqual(got[0][1], "")

    def test_key_and_actions(self):
        from simple_irc.settings.key_bindings import DEFAULT_KEYS
        from simple_irc.ui import actions, typed_commands

        self.assertIn(("Alt+Shift+N", "/nowplaying me", ""), DEFAULT_KEYS)
        self.assertIn("/nowplaying me", [command for command, _ in actions.ACTIONS])
        self.assertIn("nowplaying", typed_commands.COMMANDS)
        self.assertIn("np", typed_commands.COMMANDS)
