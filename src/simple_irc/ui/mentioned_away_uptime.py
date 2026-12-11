"""Answering whoever mentioned you (/mentioned, release 3.72), who is away
(/awaylist, release 3.73), and how long things have run (/uptime, release 3.74).

  /mentioned   Alt+Shift+M: puts "bob: " in the typing box, for the last
               person who mentioned you in the channel you are in
  /awaylist    who in the channel you are in is marked away, on servers that
               say so (away-notify, or after the people list asked)
  /uptime      how long the program has been open, how long each server has
               been connected, and how many messages have come in
  /shareclient Control+Shift+5: puts a message about this program, its version,
               your nickname and where to get it, in the typing box (release 6.7)"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.app_info import UPDATE_PAGE, VERSION
from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

MAX_AWAY_NAMED = 30


def mentioned(frame: MainFrame) -> None:
    """/mentioned."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    nick = conn.last_mentioner.get(irc_lower(conn.channel))
    if not nick:
        say(f"No one has mentioned you in {conn.channel} since the program started.")
        return
    box = frame.input_box
    box.SetValue(f"{nick}: ")
    box.SetInsertionPointEnd()
    box.SetFocus()
    say(f"Answering {nick}.")


def share_client(frame: MainFrame) -> None:
    """/shareclient: a message about this program in the typing box, to send with
    Enter or change first. "by" is your nickname on the server you are on."""
    conn = frame.servers.active
    nick = f" by {conn.nick}" if conn is not None and conn.nick else ""
    box = frame.input_box
    box.SetValue(
        f"This client is the latest version of Simple IRC, version {VERSION}{nick}. "
        f"It can be found at {UPDATE_PAGE}"
    )
    box.SetInsertionPointEnd()
    box.SetFocus()
    frame.review.speak_now("A message about this program is in the typing box. Enter sends it.")


def away_list(frame: MainFrame) -> None:
    """/awaylist."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    place = conn.channel
    here = conn.members.channels.get(irc_lower(place), {})
    away = sorted((name for key, (_, name) in here.items() if conn.members.is_away(key)), key=str.lower)
    if not away:
        say(f"No one in {place} is marked away, as far as the server has said.")
        return
    shown = away[:MAX_AWAY_NAMED]
    more = f", and {len(away) - MAX_AWAY_NAMED} more" if len(away) > MAX_AWAY_NAMED else ""
    who = "1 person" if len(away) == 1 else f"{len(away)} people"
    say(f"{who} in {place} {'is' if len(away) == 1 else 'are'} away: {', '.join(shown)}{more}.")


def uptime(frame: MainFrame) -> None:
    """/uptime."""
    now = time.time()
    parts = [f"The program has been open {how_long(max(now - frame.started, 1))}."]
    for conn in frame.connections:
        if conn.connected and conn.connected_at:
            parts.append(f"{conn.name} connected {how_long(max(now - conn.connected_at, 1))}.")
    channel = sum(sum(counts.values()) for conn in frame.connections for counts in conn.stats.values())
    private = sum(conn.private_count for conn in frame.connections)
    parts.append(f"{channel} channel messages and {private} private messages since it opened.")
    frame.review.speak_now(" ".join(parts))
