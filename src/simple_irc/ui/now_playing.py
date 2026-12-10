"""What is playing (/nowplaying, release 3.99): the song or video playing in
Spotify, YouTube in a browser, Apple Music, iTunes, VLC and other players.

Windows already knows: players tell it, for the media keys and the volume
panel. The program asks Windows through its own PowerShell, so nothing extra
is installed. Nothing is ever sent unless you type /nowplaying.

  /nowplaying, /np     says what is playing in the channel you are in, as an
                       action: "* Apple is listening to Song by Artist on YouTube"
  /nowplaying me       just tells you, and sends nothing (Alt+Shift+N)"""

from __future__ import annotations

import base64
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import wx

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

WAIT_SECONDS = 15

# Asks Windows for every player's media session, then lists the window titles,
# which say the site (such as YouTube) a browser is playing from. Tabs and line
# breaks in titles become spaces, so each line is one thing.
SCRIPT = r"""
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
foreach ($s in $mgr.GetSessions()) {
  $p = Wait-Op ($s.TryGetMediaPropertiesAsync()) ([{MT}MediaProperties])
  $fields = @((Clean $s.SourceAppUserModelId), $s.GetPlaybackInfo().PlaybackStatus,
    (Clean $p.Title), (Clean $p.Artist), (Clean $p.AlbumTitle))
  "S`t" + ($fields -join "`t")
}
Get-Process | Where-Object { $_.MainWindowTitle } | ForEach-Object { "W`t" + (Clean $_.MainWindowTitle) }
""".replace("{MT}", "Windows.Media.Control.GlobalSystemMediaTransportControlsSession")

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


def ask_windows() -> str:
    """Run the script and return what it printed. Raises OSError or subprocess errors."""
    encoded = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")
    done = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True,
        timeout=WAIT_SECONDS,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    if done.returncode != 0:
        lines = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise OSError(lines[-1] if lines else "PowerShell could not answer")
    return done.stdout.decode("utf-8", "replace")


def find_playing(then: Callable[[Playing | None, str], None]) -> None:
    """Ask Windows in the background, then call then(playing, problem) on the window's thread."""

    def work() -> None:
        try:
            result: Playing | None = choose(parse(ask_windows()))
            problem = ""
        except (OSError, subprocess.SubprocessError) as error:
            result, problem = None, str(error) or "no answer"
        wx.CallAfter(then, result, problem)

    threading.Thread(target=work, daemon=True).start()


def heard(playing: Playing) -> str:
    """What you hear for /nowplaying me."""
    where = f"on {playing.site} in {playing.app}" if playing.site else f"in {playing.app}"
    state = "Paused" if playing.status == "Paused" else "Playing"
    album = f", from {playing.album}" if playing.album and playing.album != playing.title else ""
    return f"{state} {where}: {playing.song}{album}."


def shared(playing: Playing) -> str:
    """The action sent for /nowplaying."""
    where = f" on {playing.source}" if playing.source else ""
    return f"is listening to {playing.song}{where}"


def now_playing(frame: MainFrame, argument: str) -> None:
    """/nowplaying [me]."""
    say = frame.review.speak_now
    just_me = argument.strip().lower() == "me"
    if argument.strip() and not just_me:
        say("Usage: /nowplaying says what is playing in this channel; /nowplaying me just tells you.")
        return
    if sys.platform != "win32":
        say("Now playing needs Windows.")
        return
    conn = frame.servers.active
    channel = conn.channel if conn else None
    if not just_me and (conn is None or not conn.connected or not channel):
        say("You are not in a channel. /nowplaying me tells just you what is playing.")
        return

    def then(playing: Playing | None, problem: str) -> None:
        if problem:
            say(f"Could not find out what is playing: {problem}")
        elif playing is None:
            say("Nothing is playing.")
        elif just_me:
            say(heard(playing))
        elif playing.status != "Playing":
            say(f"Nothing is playing, so nothing was sent. {heard(playing)}")
        elif conn is not None and channel and conn.connected:
            text = shared(playing)
            conn.send_chat(channel, text, action=True)
            own = "* " + conn.nick + " " + text
            conn.show_own(conn.channel_label(channel, own), channel, own)

    find_playing(then)
