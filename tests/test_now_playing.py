"""Release 3.99: what is playing (/nowplaying, /np, Alt+Shift+N), in now_playing.py.
Windows is never really asked: what its script prints is made up here."""

import subprocess
import time
import unittest
from unittest import mock

import wx

import support  # a throwaway settings folder, and Windows never really asked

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
        failed = subprocess.CompletedProcess([], 1, b"", b"Access is denied.\r\nAt line:1 char:1\r\n")
        with (
            mock.patch("simple_irc.ui.now_playing.subprocess.run", return_value=failed),
            self.assertRaisesRegex(OSError, "Access is denied"),
        ):
            support.REAL_ASK_WINDOWS()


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
        with (
            mock.patch("simple_irc.ui.now_playing.ask_windows", return_value=YOUTUBE),
            mock.patch("simple_irc.ui.now_playing.in_background", support.REAL_IN_BACKGROUND),
        ):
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


class WordsTests(WindowTestCase):
    """Release 4.0: your own words for /nowplaying."""

    def test_shared_in_your_words(self):
        playing = choose(parse(YOUTUBE))
        assert playing is not None
        self.assertEqual(
            shared(playing, "is jamming to"), "is jamming to Gorilla Facts by Animal Channel on YouTube"
        )
        self.assertEqual(
            shared(playing, "plays {song} loudly"), "plays Gorilla Facts by Animal Channel on YouTube loudly"
        )
        self.assertEqual(
            shared(playing, "  \n "), "is listening to Gorilla Facts by Animal Channel on YouTube"
        )
        self.assertEqual(len(now_playing.clean_words("x" * 300)), now_playing.WORDS_LONGEST)

    def test_words_command(self):
        self.frame.commands.handle("/nowplaying words")
        self.assertIn("/nowplaying says: is listening to.", self.speaker.spoken[-1])
        self.frame.commands.handle("/nowplaying words   is   jamming to")
        self.assertEqual(self.speaker.spoken[-1], "/nowplaying will say: is jamming to.")
        self.assertEqual(self.frame.settings.now_playing_words, "is jamming to")
        conn = self.sign_in()
        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            answered(YOUTUBE),
        ):
            self.frame.commands.handle("/np")
        self.assertIn(
            "PRIVMSG #test :\x01ACTION is jamming to Gorilla Facts by Animal Channel on YouTube\x01",
            conn.sent,
        )
        self.frame.commands.handle("/nowplaying words off")
        self.assertEqual(self.speaker.spoken[-1], "/nowplaying will say: is listening to.")
        self.assertEqual(self.frame.settings.now_playing_words, "")


class SongWatchTests(WindowTestCase):
    """Release 4.1: hearing when the song changes."""

    def test_off_at_first(self):
        self.assertFalse(self.frame.settings.song_changes)
        self.assertFalse(self.frame.song_watch.timer.IsRunning())

    def test_says_a_new_song_only(self):
        from dataclasses import replace

        watch = self.frame.song_watch
        self.frame.settings = replace(self.frame.settings, song_changes=True)
        first = Playing("Spotify", "Playing", "Blue Song", "The Band")
        watch.got(first, "")  # the first look only learns it
        self.assertFalse(any("Now playing" in said for said in self.speaker.spoken))
        watch.got(first, "")
        watch.got(Playing("Spotify", "Paused", "Blue Song", "The Band"), "")
        watch.got(first, "")  # going on again is not new
        self.assertFalse(any("Now playing" in said for said in self.speaker.spoken))
        watch.got(Playing("Chrome", "Playing", "Gorilla Facts", "Animal Channel", site="YouTube"), "")
        self.assertEqual(self.speaker.spoken[-1], "Now playing: Gorilla Facts by Animal Channel, on YouTube.")
        watch.got(None, "PowerShell could not answer")  # a problem is not said while watching
        self.assertEqual(self.speaker.spoken[-1], "Now playing: Gorilla Facts by Animal Channel, on YouTube.")

    def test_nothing_playing_at_first_then_a_song(self):
        from dataclasses import replace

        watch = self.frame.song_watch
        self.frame.settings = replace(self.frame.settings, song_changes=True)
        watch.got(None, "")
        watch.got(Playing("Spotify", "Playing", "Blue Song", "The Band"), "")
        self.assertEqual(self.speaker.spoken[-1], "Now playing: Blue Song by The Band, on Spotify.")

    def test_setting_starts_and_stops_it(self):
        from dataclasses import replace

        watch = self.frame.song_watch
        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch("simple_irc.ui.now_playing.find_playing") as find,
        ):
            self.frame.settings = replace(self.frame.settings, song_changes=True)
            watch.apply_setting()
            self.assertTrue(watch.timer.IsRunning())
            find.assert_called_once()
            self.frame.settings = replace(self.frame.settings, song_changes=False)
            watch.apply_setting()
            self.assertFalse(watch.timer.IsRunning())

    def test_check_box_on_notifications_tab(self):
        from simple_irc.ui.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self.frame, self.frame.settings)
        try:
            self.assertFalse(dialog.song_changes_box.GetValue())
            dialog.song_changes_box.SetValue(True)
            self.assertTrue(dialog.get_settings().song_changes)
        finally:
            dialog.Destroy()


class MediaTests(WindowTestCase):
    """Release 4.2: /media pause, next and back."""

    def test_answers(self):
        self.assertIn("No player is open", now_playing.media_answer("NONE\r\n"))
        self.assertIn("No player is open", now_playing.media_answer(""))
        self.assertEqual(now_playing.media_answer("F\tSpotify.exe\r\n"), "Spotify did not do that.")
        self.assertEqual(
            now_playing.media_answer(SPOTIFY_PAUSED),
            "Paused in Spotify: Blue Song by The Band, from Blue Album.",
        )

    def test_command(self):
        self.frame.commands.handle("/media")
        self.assertIn("Usage: /media pause", self.speaker.spoken[-1])
        scripts = []

        def fake(script, then):
            scripts.append(script)
            then("S\tSpotify.exe\tPlaying\tNext Song\tThe Band\t\r\n", "")

        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch("simple_irc.ui.now_playing.in_background", fake),
        ):
            self.frame.commands.handle("/media next")
            self.assertEqual(self.speaker.spoken[-1], "Playing in Spotify: Next Song by The Band.")
            self.frame.commands.handle("/media pause")
            self.frame.commands.handle("/media back")
        self.assertIn("TrySkipNextAsync", scripts[0])
        self.assertIn("TryTogglePlayPauseAsync", scripts[1])
        self.assertIn("TrySkipPreviousAsync", scripts[2])
        self.assertNotIn("{DO}", scripts[0] + scripts[1] + scripts[2])

    def test_a_problem_is_said(self):
        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch("simple_irc.ui.now_playing.in_background", lambda script, then: then("", "No access")),
        ):
            self.frame.commands.handle("/media pause")
        self.assertEqual(self.speaker.spoken[-1], "Could not control the player: No access")

    def test_powershell_errors_are_plain(self):
        wrapped = (
            '#< CLIXML\r\n<Objs Version="1.1.0.1"><S S="Error">At line:3 char:1_x000D__x000A_</S>'
            '<S S="Error">+ Thing_x000D__x000A_</S>'
            '<S S="Error">Access &amp; more is denied._x000D__x000A_</S></Objs>'
        )
        self.assertEqual(now_playing.error_text(wrapped), "Access & more is denied.")
        self.assertEqual(now_playing.error_text(""), "PowerShell could not answer")

    def test_keys(self):
        from simple_irc.settings.key_bindings import DEFAULT_KEYS

        for key, command in (
            ("Alt+Shift+K", "/media pause"),
            ("Alt+Shift+PageDown", "/media next"),
            ("Alt+Shift+PageUp", "/media back"),
        ):
            self.assertIn((key, command, ""), DEFAULT_KEYS)


class SongsTests(WindowTestCase):
    """Release 4.3: /songs, the last songs heard."""

    def test_none_yet(self):
        self.frame.commands.handle("/songs")
        self.assertIn("No songs yet.", self.speaker.spoken[-1])

    def test_kept_newest_first_without_repeats(self):
        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            answered(YOUTUBE),
        ):
            self.frame.commands.handle("/nowplaying me")
            self.frame.commands.handle("/nowplaying me")  # the same song is kept once
        with answered(SPOTIFY_PAUSED):
            self.frame.commands.handle("/nowplaying me")  # paused: not kept
        now_playing.remember(self.frame, Playing("Spotify", "Playing", "Blue Song", "The Band"))
        self.frame.commands.handle("/songs")
        said = self.speaker.spoken[-1]
        self.assertTrue(
            said.startswith("2 songs, newest first: Blue Song by The Band, on Spotify, 1 second ago; "), said
        )
        self.assertIn("Gorilla Facts by Animal Channel, on YouTube, ", said)

    def test_only_ten_kept(self):
        for number in range(15):
            now_playing.remember(self.frame, Playing("Spotify", "Playing", f"Song {number}"))
        self.assertEqual(len(self.frame.song_watch.songs), 10)
        self.assertEqual(self.frame.song_watch.songs[-1][1], "Song 14, on Spotify")

    def test_media_and_watch_keep_songs(self):
        from dataclasses import replace

        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch(
                "simple_irc.ui.now_playing.in_background",
                lambda script, then: then("S\tSpotify.exe\tPlaying\tNext Song\tThe Band\t\r\n", ""),
            ),
        ):
            self.frame.commands.handle("/media next")
        self.frame.settings = replace(self.frame.settings, song_changes=True)
        self.frame.song_watch.got(Playing("Chrome", "Playing", "A Video", site="YouTube"), "")
        kept = [song for _, song in self.frame.song_watch.songs]
        self.assertEqual(kept, ["Next Song by The Band, on Spotify", "A Video, on YouTube"])


class ShuffleRepeatTests(WindowTestCase):
    """Release 4.4: /media shuffle and /media repeat."""

    def test_answers(self):
        answer = now_playing.toggle_answer
        self.assertEqual(answer("SH\tSpotify.exe\tTrue\r\n"), "Shuffle is on in Spotify.")
        self.assertEqual(answer("SH\tSpotify.exe\tFalse\r\n"), "Shuffle is off in Spotify.")
        self.assertEqual(answer("RP\tSpotify.exe\tList\r\n"), "Repeat is on, for all in Spotify.")
        self.assertEqual(answer("RP\tSpotify.exe\tTrack\r\n"), "Repeat is on, for this song in Spotify.")
        self.assertEqual(answer("RP\tSpotify.exe\tNone\r\n"), "Repeat is off in Spotify.")
        self.assertEqual(answer("U\tChrome\r\n"), "Chrome cannot do that, or not from here.")
        self.assertEqual(answer("F\tSpotify.exe\r\n"), "Spotify did not do that.")
        self.assertIn("No player is open", answer("NONE\r\n"))

    def test_command(self):
        scripts = []

        def fake(script, then):
            scripts.append(script)
            then("SH\tSpotify.exe\tTrue\r\n", "")

        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch("simple_irc.ui.now_playing.in_background", fake),
        ):
            self.frame.commands.handle("/media shuffle")
            self.assertEqual(self.speaker.spoken[-1], "Shuffle is on in Spotify.")
            self.frame.commands.handle("/media repeat")
        self.assertIn("'shuffle' -eq 'shuffle'", scripts[0])
        self.assertIn("'repeat' -eq 'shuffle'", scripts[1])
        self.assertNotIn("{WHAT}", scripts[0] + scripts[1])
        self.assertNotIn("{MT}", scripts[0])
        self.frame.commands.handle("/media louder")
        self.assertIn("/media shuffle and /media repeat", self.speaker.spoken[-1])


class TimelineTests(WindowTestCase):
    """Releases 4.6 and 4.7: /media where, forward and rewind."""

    def test_answers(self):
        answer = now_playing.timeline_answer
        self.assertEqual(answer("TL\tSpotify.exe\tPlaying\t83\t225\r\n"), "1:23 of 3:45, playing in Spotify.")
        self.assertEqual(
            answer("TL\tChrome\tPaused\t3725\t7200\r\n"), "1:02:05 of 2:00:00, paused in Chrome."
        )
        self.assertEqual(answer("TL\tChrome\tPlaying\t300\t200\r\n"), "3:20 of 3:20, playing in Chrome.")
        self.assertEqual(
            answer("TL\tvlc.exe\tStopped\t5\t0\r\n"),
            "0:05 in, stopped in VLC, which does not say how long it is.",
        )
        self.assertEqual(answer("U\tChrome\r\n"), "Chrome cannot jump, or does not say how long it is.")
        self.assertEqual(answer("F\tSpotify.exe\r\n"), "Spotify did not do that.")
        self.assertIn("No player is open", answer("NONE\r\n"))

    def test_jump_seconds(self):
        jump = now_playing.jump_seconds
        self.assertEqual(jump(""), 10)
        self.assertEqual(jump("30"), 30)
        self.assertEqual(jump("30s"), 30)
        self.assertEqual(jump("1m30s"), 90)
        self.assertIsNone(jump("soon"))
        self.assertIsNone(jump("0"))

    def test_command(self):
        scripts = []

        def fake(script, then):
            scripts.append(script)
            then("TL\tSpotify.exe\tPlaying\t83\t225\r\n", "")

        with (
            mock.patch("simple_irc.ui.now_playing.sys.platform", "win32"),
            mock.patch("simple_irc.ui.now_playing.in_background", fake),
        ):
            self.frame.commands.handle("/media where")
            self.assertEqual(self.speaker.spoken[-1], "1:23 of 3:45, playing in Spotify.")
            self.frame.commands.handle("/media forward 30s")
            self.frame.commands.handle("/media rewind")
            self.frame.commands.handle("/media rewind 1m")
        self.assertIn("$delta = 0\n", scripts[0])
        self.assertIn("$delta = 30\n", scripts[1])
        self.assertIn("$delta = -10\n", scripts[2])
        self.assertIn("$delta = -60\n", scripts[3])
        self.assertNotIn("{MT}", scripts[0])
        self.frame.commands.handle("/media forward soon")
        self.assertIn("Usage: /media forward or /media rewind", self.speaker.spoken[-1])
        self.frame.commands.handle("/media where now")
        self.assertIn("Usage: /media forward or /media rewind", self.speaker.spoken[-1])
        self.frame.commands.handle("/media next 3")
        self.assertIn("Usage: /media pause", self.speaker.spoken[-1])


class SleepTimerTests(WindowTestCase):
    """Release 4.10: /media sleep."""

    def setUp(self):
        super().setUp()
        windows = mock.patch("simple_irc.ui.now_playing.sys.platform", "win32")
        windows.start()
        self.addCleanup(windows.stop)
        self.addCleanup(lambda: self.frame.song_watch.sleep and self.frame.song_watch.sleep.Stop())

    def test_set_ask_and_stop(self):
        self.frame.commands.handle("/media sleep")
        self.assertIn("No sleep timer.", self.speaker.spoken[-1])
        self.frame.commands.handle("/media sleep 30m")
        self.assertEqual(self.speaker.spoken[-1], "Your player will pause in 30 minutes.")
        self.frame.commands.handle("/media sleep")
        self.assertIn("The sleep timer pauses your player in 30 minutes", self.speaker.spoken[-1])
        self.frame.commands.handle("/media sleep 1h")  # a new time replaces the old one
        self.assertEqual(self.speaker.spoken[-1], "Your player will pause in 1 hour.")
        self.frame.commands.handle("/media sleep off")
        self.assertEqual(self.speaker.spoken[-1], "Sleep timer stopped. Your player keeps playing.")
        self.frame.commands.handle("/media sleep off")
        self.assertEqual(self.speaker.spoken[-1], "No sleep timer was set.")
        self.frame.commands.handle("/media sleep soon")
        self.assertIn("Usage: /media sleep", self.speaker.spoken[-1])

    def test_pauses_only_when_up(self):
        scripts = []
        for output, expected in (
            (
                "S\tSpotify.exe\tPaused\tBlue Song\tThe Band\t\r\n",
                "The sleep timer is up: Spotify is paused.",
            ),
            ("NONE\r\n", "The sleep timer is up, but no player is open."),
            (
                "F\tSpotify.exe\r\n",
                "The sleep timer is up, but Spotify did not pause: it may be paused already.",
            ),
        ):

            def fake(script, then, output=output):
                scripts.append(script)
                then(output, "")

            with mock.patch("simple_irc.ui.now_playing.in_background", fake):
                now_playing.fall_asleep(self.frame)
            settle()
            self.assertEqual(self.speaker.spoken[-1], expected)
        self.assertIn("TryPauseAsync", scripts[0])
        self.assertNotIn("TryTogglePlayPauseAsync", scripts[0])
        self.assertIsNone(self.frame.song_watch.sleep)
