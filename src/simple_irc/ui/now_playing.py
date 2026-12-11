"""What is playing (/nowplaying, release 3.99): the song or video playing in
Spotify, YouTube in a browser, Apple Music, iTunes, VLC and other players.

Windows already knows: players tell it, for the media keys and the volume
panel. The program asks Windows through its own PowerShell, so nothing extra
is installed. Nothing is ever sent unless you type /nowplaying.

  /nowplaying, /np     says what is playing in the channel you are in, as an
                       action: "* Apple is listening to Song by Artist on YouTube"
  /nowplaying me       just tells you, and sends nothing (Alt+Shift+N)
  /nowplaying words is jamming to
                       your own words instead of "is listening to" (release 4.0);
                       {song} in them places the song; /nowplaying words off
                       goes back
  /media pause, next, back
                       plays or pauses, skips, or goes back, in the player
                       Windows says is in use (Alt+Shift+K, Alt+Shift+PageDown,
                       Alt+Shift+PageUp; release 4.2)

  /media shuffle, /media repeat
                       shuffle on or off; repeat off, all, or this song, in
                       turn (release 4.4)
  /media where         how far through the song or video: "1:23 of 3:45"
                       (release 4.6; Alt+Shift+I since 4.9)
  /media sleep 30m     pauses the player after 30 minutes; /media sleep says how
                       long is left, /media sleep off stops it (release 4.10)
  /media forward 30s, /media rewind 30s
                       jump ahead or back, 10 seconds if no time is given
                       (release 4.7)
  /songs               the last 10 songs heard since the program started,
                       newest first (release 4.3)

With "Tell me when the song playing changes" ticked on the Notifications tab
(release 4.1, off at first), the program looks every few seconds and says a
new song or video when one starts. It only tells you; nothing is sent."""

from __future__ import annotations

import base64
import html
import re
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import wx

from simple_irc.settings.settings_store import save_settings
from simple_irc.ui import speech
from simple_irc.ui.reminders import MAX_SECONDS, TIME_HELP, how_long, parse_time

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

WAIT_SECONDS = 15
DEFAULT_WORDS = "is listening to"
WORDS_LONGEST = 100
WATCH_MS = 5000  # how often to look for a new song, with the setting on
SONGS_KEPT = 10  # for /songs
JUMP_SECONDS = 10  # /media forward and rewind with no time given
# /media: the word you type -> what Windows is asked, and how long to wait before
# asking what plays then (the player needs a moment to change song).
MEDIA = {
    "pause": ("TryTogglePlayPauseAsync", 600),
    "play": ("TryTogglePlayPauseAsync", 600),
    "next": ("TrySkipNextAsync", 1500),
    "back": ("TrySkipPreviousAsync", 1500),
}
SLEEP_PAUSE = "TryPauseAsync"  # pause only: a toggle would start a paused player

# Asks Windows for every player's media session, then lists the window titles,
# which say the site (such as YouTube) a browser is playing from. Tabs and line
# breaks in titles become spaces, so each line is one thing.
HEAD = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Op($op, [Type]$type) {
  $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
function Clean($text) { if ($null -eq $text) { '' } else { $text -replace "[`t`r`n]", ' ' } }
[void][{MT}Manager, Windows.Media.Control, ContentType = WindowsRuntime]
$mgr = Wait-Op ([{MT}Manager]::RequestAsync()) ([{MT}Manager])
function Tell($s) {
  $p = Wait-Op ($s.TryGetMediaPropertiesAsync()) ([{MT}MediaProperties])
  $fields = @((Clean $s.SourceAppUserModelId), $s.GetPlaybackInfo().PlaybackStatus,
    (Clean $p.Title), (Clean $p.Artist), (Clean $p.AlbumTitle))
  "S`t" + ($fields -join "`t")
}
"""
SCRIPT = (
    HEAD
    + r"""
foreach ($s in $mgr.GetSessions()) { Tell $s }
Get-Process | Where-Object { $_.MainWindowTitle } | ForEach-Object { "W`t" + (Clean $_.MainWindowTitle) }
"""
)
# /media: {DO} and {WAIT} are filled in. NONE: no player; F: the player said no.
MEDIA_SCRIPT = (
    HEAD
    + r"""
$s = $mgr.GetCurrentSession()
if ($null -eq $s) { 'NONE'; exit }
$ok = Wait-Op ($s.{DO}()) ([bool])
if (-not $ok) { "F`t" + (Clean $s.SourceAppUserModelId); exit }
Start-Sleep -Milliseconds {WAIT}
Tell $s
"""
)
# /media shuffle and repeat: SH or RP, the player and how it is set now; U if the
# player cannot do it. Repeat goes off, all (List), this song (Track), off again.
TOGGLE_SCRIPT = (
    HEAD
    + r"""
$s = $mgr.GetCurrentSession()
if ($null -eq $s) { 'NONE'; exit }
$app = Clean $s.SourceAppUserModelId
$info = $s.GetPlaybackInfo()
if ('{WHAT}' -eq 'shuffle') {
  $now = $info.IsShuffleActive
  if ($null -eq $now) { "U`t" + $app; exit }
  $ok = Wait-Op ($s.TryChangeShuffleActiveAsync(-not $now)) ([bool])
  if (-not $ok) { "F`t" + $app; exit }
  "SH`t" + $app + "`t" + (-not $now)
} else {
  $now = $info.AutoRepeatMode
  if ($null -eq $now) { "U`t" + $app; exit }
  $next = @{ 'None' = 'List'; 'List' = 'Track'; 'Track' = 'None' }[$now.ToString()]
  $ok = Wait-Op ($s.TryChangeAutoRepeatModeAsync([Enum]::Parse($now.GetType(), $next))) ([bool])
  if (-not $ok) { "F`t" + $app; exit }
  "RP`t" + $app + "`t" + $next
}
"""
)
# /media where, forward and rewind: TL, the player, whether it plays, and the
# seconds through and long; {DELTA} seconds to jump first (0 for none). A player
# that does not say how long it is gives 0. Whole seconds, so no decimal comma.
TIMELINE_SCRIPT = (
    HEAD
    + r"""
$s = $mgr.GetCurrentSession()
if ($null -eq $s) { 'NONE'; exit }
$app = Clean $s.SourceAppUserModelId
function Where-At($s) {
  $tl = $s.GetTimelineProperties()
  $state = $s.GetPlaybackInfo().PlaybackStatus.ToString()
  $at = $tl.Position.TotalSeconds
  if ($state -eq 'Playing') { $at += ([DateTimeOffset]::Now - $tl.LastUpdatedTime).TotalSeconds }
  @($at, ($tl.EndTime.TotalSeconds - $tl.StartTime.TotalSeconds), $state)
}
$w = Where-At $s
$delta = {DELTA}
if ($delta -ne 0) {
  if ($w[1] -le 0) { "U`t" + $app; exit }
  $to = [Math]::Max(0, [Math]::Min($w[1] - 1, $w[0] + $delta))
  $ok = Wait-Op ($s.TryChangePlaybackPositionAsync([long]($to * 10000000))) ([bool])
  if (-not $ok) { "F`t" + $app; exit }
  Start-Sleep -Milliseconds 500
  $w = Where-At $s
}
"TL`t" + $app + "`t" + $w[2] + "`t" + [int]$w[0] + "`t" + [int]$w[1]
"""
)
MT = "Windows.Media.Control.GlobalSystemMediaTransportControlsSession"
SCRIPT = SCRIPT.replace("{MT}", MT)
MEDIA_SCRIPT = MEDIA_SCRIPT.replace("{MT}", MT)
TOGGLE_SCRIPT = TOGGLE_SCRIPT.replace("{MT}", MT)
TIMELINE_SCRIPT = TIMELINE_SCRIPT.replace("{MT}", MT)
REPEAT_SAID = {
    "None": "Repeat is off",
    "List": "Repeat is on, for all",
    "Track": "Repeat is on, for this song",
}

# Part of the player's name Windows gives -> the name to say. First match wins.
APPS = (
    ("spotify", "Spotify"),
    ("applemusic", "Apple Music"),
    ("itunes", "iTunes"),
    ("zunemusic", "Media Player"),
    ("mediaplayer", "Media Player"),
    ("vlc", "VLC"),
    ("foobar", "foobar2000"),
    ("winamp", "Winamp"),
    ("musicbee", "MusicBee"),
    ("aimp", "AIMP"),
    ("tidal", "Tidal"),
    ("deezer", "Deezer"),
    ("amazonmusic", "Amazon Music"),
    ("msedge", "Edge"),
    ("chrome", "Chrome"),
    ("firefox", "Firefox"),
    ("opera", "Opera"),
    ("brave", "Brave"),
    ("vivaldi", "Vivaldi"),
)
BROWSERS = {"Edge", "Chrome", "Firefox", "Opera", "Brave", "Vivaldi"}
# Sites a browser window's title can name. YouTube Music before YouTube.
SITES = ("YouTube Music", "YouTube", "SoundCloud", "Bandcamp", "Twitch", "Spotify", "Deezer", "Tidal")


@dataclass
class Playing:
    """One player's song or video."""

    app: str
    status: str
    title: str
    artist: str = ""
    album: str = ""
    site: str = ""

    @property
    def song(self) -> str:
        """The title, and who by when Windows was told."""
        return f"{self.title} by {self.artist}" if self.artist else self.title

    @property
    def source(self) -> str:
        """Where it plays: the site in a browser, else the player; "" for a browser alone."""
        if self.site:
            return self.site
        return "" if self.app in BROWSERS else self.app


def app_name(app_id: str) -> str:
    """A player's name to say, from the name Windows gives it, such as Spotify.exe."""
    low = app_id.lower().replace(" ", "")
    for part, name in APPS:
        if part in low:
            return name
    name = app_id.rpartition("\\")[2].partition("!")[0]
    name = name.removesuffix(".exe").removesuffix(".EXE")
    return name.rpartition(".")[2] if "_" in name else name


def parse(output: str) -> list[Playing]:
    """The players in what the script printed, with the site for those in a browser."""
    found: list[Playing] = []
    windows: list[str] = []
    for line in output.splitlines():
        parts = line.split("\t")
        if parts[0] == "S" and len(parts) >= 6 and parts[3].strip():
            app, status, title, artist, album = (part.strip() for part in parts[1:6])
            found.append(Playing(app_name(app), status, title, artist, album))
        elif parts[0] == "W" and len(parts) >= 2:
            windows.append(parts[1])
    for playing in found:
        if playing.app in BROWSERS:
            playing.site = site_for(playing.title, windows)
    return found


def site_for(title: str, windows: list[str]) -> str:
    """The site a browser plays title from, from a window title that has it; "" if not known."""
    low = title.lower()
    for window in windows:
        if low in window.lower():
            for site in SITES:
                if site.lower() in window.lower():
                    return site
    return ""


def choose(found: list[Playing]) -> Playing | None:
    """The one playing, else one paused; None if no player has anything."""
    for wanted in ("Playing", "Paused"):
        for playing in found:
            if playing.status == wanted:
                return playing
    return found[0] if found else None


def ask_windows(script: str = SCRIPT) -> str:
    """Run a script and return what it printed. Raises OSError or subprocess errors."""
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    done = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True,
        timeout=WAIT_SECONDS,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if done.returncode != 0:
        raise OSError(error_text(done.stderr.decode("utf-8", "replace")))
    return done.stdout.decode("utf-8", "replace")


def error_text(stderr: str) -> str:
    """The plain error from what PowerShell wrote: it wraps errors in XML when asked this way."""
    if "<Objs" in stderr:
        parts = re.findall(r'<S S="Error">(.*?)</S>', stderr, re.DOTALL)
        stderr = "".join(parts).replace("_x000D__x000A_", "\n")
        stderr = html.unescape(stderr)
    for line in stderr.splitlines():
        line = line.strip()
        if line and not line.startswith(("At line", "+", "#<")):
            return line
    return "PowerShell could not answer"


def in_background(script: str, then: Callable[[str, str], None], *, mac_script: str = "") -> None:
    """Run script in the background, then call then(output, problem) on the window's thread."""

    def work() -> None:
        try:
            output, problem = (ask_music(mac_script) if sys.platform == "darwin" else ask_windows(script)), ""
        except (OSError, subprocess.SubprocessError) as error:
            output, problem = "", str(error) or "no answer"
        if wx.GetApp() is not None:  # not when the program has closed meanwhile
            wx.CallAfter(then, output, problem)

    threading.Thread(target=work, daemon=True).start()


def ask_music(action: str) -> str:
    """Query or control an already running Apple Music app."""
    script = f'''
if application "Music" is not running then return "NONE"
tell application "Music"
    {action}
    if player state is stopped then return "NONE"
    if player state is playing then
        set statusText to "Playing"
    else
        set statusText to "Paused"
    end if
    set trackInfo to current track
    return "S" & tab & "Music" & tab & statusText & tab & (name of trackInfo) & tab & ¬
        (artist of trackInfo) & tab & (album of trackInfo)
end tell
'''
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script], capture_output=True, text=True,
        timeout=WAIT_SECONDS, check=False,
    )
    if result.returncode:
        raise OSError(result.stderr.strip() or "Apple Music could not answer")
    return result.stdout


def find_playing(then: Callable[[Playing | None, str], None]) -> None:
    """Ask Windows in the background, then call then(playing, problem) on the window's thread."""
    in_background(SCRIPT, lambda output, problem: then(choose(parse(output)), problem))


def heard(playing: Playing) -> str:
    """What you hear for /nowplaying me."""
    where = f"on {playing.site} in {playing.app}" if playing.site else f"in {playing.app}"
    state = "Paused" if playing.status == "Paused" else "Playing"
    album = f", from {playing.album}" if playing.album and playing.album != playing.title else ""
    return f"{state} {where}: {playing.song}{album}."


def clean_words(text: str) -> str:
    """Your own words for /nowplaying: one line, not too long; "" for the usual ones."""
    return " ".join(text.split())[:WORDS_LONGEST]


def shared(playing: Playing, words: str = "") -> str:
    """The action sent for /nowplaying, in your own words if you chose some (release 4.0)."""
    where = f" on {playing.source}" if playing.source else ""
    song = playing.song + where
    words = clean_words(words) or DEFAULT_WORDS
    return words.replace("{song}", song) if "{song}" in words else f"{words} {song}"


def set_words(frame: MainFrame, text: str) -> None:
    """/nowplaying words [text, or off] (release 4.0)."""
    say = frame.review.speak_now
    current = clean_words(frame.settings.now_playing_words)
    if not text:
        if current:
            say(f"/nowplaying says: {current}. /nowplaying words off goes back to {DEFAULT_WORDS}.")
        else:
            say(
                f"/nowplaying says: {DEFAULT_WORDS}. /nowplaying words and your own words changes it; "
                "put {song} where the song goes, if not at the end."
            )
        return
    words = "" if text.lower() == "off" else clean_words(text)
    frame.settings = replace(frame.settings, now_playing_words=words)
    told = f"/nowplaying will say: {words or DEFAULT_WORDS}."
    say(told if save_settings(frame.settings) else told + " This could not be saved.")


def now_playing(frame: MainFrame, argument: str) -> None:
    """/nowplaying [me, or words ...]."""
    say = frame.review.speak_now
    first, _, rest = argument.strip().partition(" ")
    if first.lower() == "words":
        set_words(frame, rest.strip())
        return
    just_me = first.lower() == "me" and not rest
    if argument.strip() and not just_me:
        say(
            "Usage: /nowplaying says what is playing in this channel; /nowplaying me just tells you; "
            "/nowplaying words changes what it says."
        )
        return
    if sys.platform not in ("win32", "darwin"):
        say("Now playing needs Windows or macOS.")
        return
    conn = frame.servers.active
    channel = conn.channel if conn else None
    if not just_me and (conn is None or not conn.connected or not channel):
        say("You are not in a channel. /nowplaying me tells just you what is playing.")
        return

    def then(playing: Playing | None, problem: str) -> None:
        remember(frame, playing)
        if problem:
            say(f"Could not find out what is playing: {problem}")
        elif playing is None:
            say("Nothing is playing.")
        elif just_me:
            say(heard(playing))
        elif playing.status != "Playing":
            say(f"Nothing is playing, so nothing was sent. {heard(playing)}")
        elif conn is not None and channel and conn.connected:
            text = shared(playing, frame.settings.now_playing_words)
            conn.send_chat(channel, text, action=True)
            own = "* " + conn.nick + " " + text
            conn.show_own(conn.channel_label(channel, own), channel, own)

    find_playing(then)


def media_answer(output: str) -> str:
    """What you hear after /media, from what its script printed."""
    lines = output.strip().splitlines()
    if not lines or lines[0].strip() == "NONE":
        return "No player is open, or the open player is unsupported."
    if lines[0].startswith("F\t"):
        return f"{app_name(lines[0][2:].strip())} did not do that."
    found = parse(output)
    return heard(found[0]) if found else "Done."


def toggle_answer(output: str) -> str:
    """What you hear after /media shuffle or repeat (release 4.4)."""
    parts = output.strip().split("\t")
    if parts[0] in ("SH", "RP") and len(parts) >= 3:
        app = app_name(parts[1])
        if parts[0] == "SH":
            return f"Shuffle is {'on' if parts[2] == 'True' else 'off'} in {app}."
        return f"{REPEAT_SAID.get(parts[2], 'Repeat changed')} in {app}."
    if parts[0] == "U" and len(parts) >= 2:
        return f"{app_name(parts[1])} cannot do that, or not from here."
    return media_answer(output)


def clock_time(seconds: int) -> str:
    """ "1:05", "12:30" or "1:02:03", as a player shows it."""
    hours, rest = divmod(max(0, seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def timeline_answer(output: str) -> str:
    """What you hear after /media where, forward or rewind (releases 4.6 and 4.7)."""
    parts = output.strip().split("\t")
    if parts[0] == "TL" and len(parts) >= 5:
        app, state = app_name(parts[1]), parts[2]
        try:
            at, long = int(parts[3]), int(parts[4])
        except ValueError:
            return f"{app} did not say how far through it is."
        how = "playing" if state == "Playing" else "paused" if state == "Paused" else "stopped"
        if long <= 0:
            return f"{clock_time(at)} in, {how} in {app}, which does not say how long it is."
        return f"{clock_time(min(at, long))} of {clock_time(long)}, {how} in {app}."
    if parts[0] == "U" and len(parts) >= 2:
        return f"{app_name(parts[1])} cannot jump, or does not say how long it is."
    return media_answer(output)


def jump_seconds(word: str) -> int | None:
    """Seconds to jump from "30s", "1m30s" or "30" (seconds); JUMP_SECONDS for nothing."""
    if not word:
        return JUMP_SECONDS
    if word.isdigit():
        seconds = int(word)
        return seconds if 0 < seconds <= MAX_SECONDS else None
    return parse_time(word)


def media(frame: MainFrame, argument: str) -> None:
    """/media pause, next, back, shuffle, repeat, where, forward or rewind (releases 4.2 to 4.7)."""
    say = frame.review.speak_now
    word, _, rest = argument.strip().lower().partition(" ")
    rest = rest.strip()
    if word == "sleep":
        sleep_timer(frame, rest)
        return
    wanted = MEDIA.get(word) if not rest else None
    timeline = word in ("where", "forward", "rewind")
    if wanted is None and not timeline and (word not in ("shuffle", "repeat") or rest):
        say(
            "Usage: /media pause plays or pauses, /media next skips, /media back goes back, "
            "/media shuffle and /media repeat change those, /media where says how far through, "
            "/media forward 30s or /media rewind 30s jumps, and /media sleep 30m pauses after 30 minutes."
        )
        return
    if timeline:
        seconds = 0 if word == "where" else jump_seconds(rest)
        if seconds is None or (word == "where" and rest):
            say(
                "Usage: /media forward or /media rewind and how far, such as 30s or 1m; "
                "10 seconds if not said."
            )
            return
    else:
        seconds = 0
    if sys.platform == "darwin":
        actions = {
            "pause": "playpause",
            "next": "next track",
            "back": "previous track",
            "shuffle": "set shuffle enabled to not shuffle enabled",
            "repeat": (
                "if song repeat is off then\nset song repeat to all\n"
                "else\nset song repeat to off\nend if"
            ),
        }
        if word not in actions:
            say("On macOS, /media controls Apple Music with pause, next, back, shuffle, repeat and sleep.")
            return
        def mac_answer(output: str, problem: str) -> None:
            say(problem or media_answer(output))

        in_background("", mac_answer, mac_script=actions[word])
        return
    if sys.platform != "win32":
        say("/media needs Windows or macOS.")
        return
    if timeline:
        delta = -seconds if word == "rewind" else seconds
        script = TIMELINE_SCRIPT.replace("{DELTA}", str(delta))
        answer = timeline_answer
    elif wanted is None:
        script = TOGGLE_SCRIPT.replace("{WHAT}", word)
        answer = toggle_answer
    else:
        method, wait = wanted
        script = MEDIA_SCRIPT.replace("{DO}", method).replace("{WAIT}", str(wait))
        answer = media_answer

    def then(output: str, problem: str) -> None:
        if problem:
            say(f"Could not control the player: {problem}")
            return
        found = parse(output)
        remember(frame, found[0] if found else None)
        say(answer(output))

    in_background(script, then)


class SongWatch:
    """Says a new song when one starts, with the setting on (release 4.1). Never sends anything."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.timer = wx.Timer(frame)
        frame.Bind(wx.EVT_TIMER, self.look, self.timer)
        self.last: tuple[str, str, str] | None = None
        self.songs: deque[tuple[float, str]] = deque(maxlen=SONGS_KEPT)  # (when, song), for /songs
        self.sleep: wx.CallLater | None = None  # /media sleep (release 4.10)
        self.sleep_until = 0.0
        self.started = False  # the first look only learns what is playing, saying nothing
        self.busy = False
        self.apply_setting()

    def apply_setting(self) -> None:
        """Start or stop looking, to follow the setting."""
        wanted = self.frame.settings.song_changes and sys.platform in ("win32", "darwin")
        if wanted and not self.timer.IsRunning():
            self.started = False
            self.timer.Start(WATCH_MS)
            self.look()
        elif not wanted and self.timer.IsRunning():
            self.timer.Stop()

    def look(self, event: wx.TimerEvent | None = None) -> None:
        if not self.busy:
            self.busy = True
            find_playing(self.got)

    def got(self, playing: Playing | None, problem: str) -> None:
        """What plays now: said if it is new and playing."""
        self.busy = False
        if problem or not self.frame:  # not into a window closed meanwhile
            return
        first, self.started = not self.started, True
        remember(self.frame, playing)
        if playing is None or playing.status != "Playing":
            return  # paused or stopped: the same song going on again is not new
        key = (playing.app, playing.title, playing.artist)
        if key != self.last and not first and self.frame.settings.song_changes:
            where = f", on {playing.source}" if playing.source else ""
            said = f"Now playing: {playing.song}{where}."
            speech.say(self.frame.spoken(said), interrupt=False, braille=self.frame.settings.braille)
        self.last = key


def remember(frame: MainFrame, playing: Playing | None) -> None:
    """Keep a song that is playing for /songs, unless it is the one kept last (release 4.3)."""
    if playing is None or playing.status != "Playing":
        return
    where = f", on {playing.source}" if playing.source else ""
    text = playing.song + where
    songs = frame.song_watch.songs
    if not songs or songs[-1][1] != text:
        songs.append((time.time(), text))


def songs(frame: MainFrame) -> None:
    """/songs (release 4.3)."""
    say = frame.review.speak_now
    kept = list(frame.song_watch.songs)
    if not kept:
        say(
            "No songs yet. Songs are kept when /nowplaying, /media or "
            '"Tell me when the song playing changes" hears them.'
        )
        return
    now = time.time()
    listed = "; ".join(f"{song}, {how_long(max(1, now - when))} ago" for when, song in reversed(kept))
    count = len(kept)
    say(f"{count} song{'' if count == 1 else 's'}, newest first: {listed}.", as_written=True)


def sleep_timer(frame: MainFrame, word: str) -> None:
    """/media sleep [how long, or off] (release 4.10)."""
    say = frame.review.speak_now
    watch = frame.song_watch
    running = watch.sleep is not None and watch.sleep.IsRunning()
    if not word:
        if running:
            say(f"The sleep timer pauses your player in {how_long(watch.sleep_until - time.time())}.")
        else:
            say("No sleep timer. /media sleep 30m pauses your player after 30 minutes.")
        return
    if word == "off":
        if running and watch.sleep is not None:
            watch.sleep.Stop()
            say("Sleep timer stopped. Your player keeps playing.")
        else:
            say("No sleep timer was set.")
        watch.sleep = None
        return
    seconds = parse_time(word)
    if seconds is None:
        say("Usage: /media sleep and how long, such as 30m or 1h; /media sleep off stops it. " + TIME_HELP)
        return
    if sys.platform not in ("win32", "darwin"):
        say("/media needs Windows or macOS.")
        return
    if running and watch.sleep is not None:
        watch.sleep.Stop()
    watch.sleep_until = time.time() + seconds
    watch.sleep = wx.CallLater(int(seconds * 1000), fall_asleep, frame)
    say(f"Your player will pause in {how_long(seconds)}.")


def fall_asleep(frame: MainFrame) -> None:
    """The sleep timer is up: pause the player (pause only, never play)."""
    frame.song_watch.sleep = None
    script = MEDIA_SCRIPT.replace("{DO}", SLEEP_PAUSE).replace("{WAIT}", "300")

    def then(output: str, problem: str) -> None:
        if problem:
            told = f"The sleep timer could not pause your player: {problem}"
        elif output.strip() in ("", "NONE"):
            told = "The sleep timer is up, but no player is open."
        elif output.startswith("F\t"):
            app = app_name(output[2:].strip())
            told = f"The sleep timer is up, but {app} did not pause: it may be paused already."
        else:
            found = parse(output)
            app = found[0].app if found else "your player"
            told = f"The sleep timer is up: {app} is paused."
        frame.add_message(told, speak=True)

    if sys.platform == "darwin":
        in_background("", then, mac_script="pause")
    else:
        in_background(script, then)
