"""Where you are (/where, release 3.54), the topic before it changed (/oldtopic,
release 3.55), and favourite channels (/pin, release 3.56).

  /where          Alt+Shift+W: the channel or conversation you are in, its
                  server, how many people, and anything you set for it:
                  snoozed, what is spoken, a note, a favourite
  /oldtopic       what the topic of the channel you are in was before it last
                  changed, who changed it, and how long ago
  /pin            makes the channel or conversation you are in a favourite;
                  /unpin stops; /pinned lists them
  /pinned next    Alt+Shift+P: goes to the next favourite you are in, skipping
                  the rest. Favourites are kept, for each server."""

from __future__ import annotations

import time
from datetime import datetime
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.settings_store import MAX_PINNED, place_note
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

SPOKEN = {
    "mentions": "only mentions are spoken",
    "off": "nothing is spoken",
    "friends": "only friends and mentions are spoken",  # release 6.4
}


def is_pinned(frame: MainFrame, conn: ServerConnection, place: str) -> bool:
    return (conn.profile.id, irc_lower(place)) in {(s, p) for s, p, _ in frame.settings.pinned}


def where(frame: MainFrame) -> None:
    """/where."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None:
        say("No server is set up. Press Control+comma to add one.")
        return
    if not conn.channel:
        state = "connected" if conn.connected else "not connected"
        say(f"The status window of {conn.name}, {state}.")
        return
    place = conn.channel
    parts = [f"{place} on {conn.name}"]
    if place[:1] in ("#", "&"):
        count = len(conn.members.channels.get(irc_lower(place), {}))
        parts.append("1 person" if count == 1 else f"{count} people")
    else:
        parts.append("a private conversation")
    until = conn.snoozed_until(place)
    if until:
        parts.append(f"snoozed until {datetime.fromtimestamp(until):%H:%M}")
    mode = conn.chosen_speech_mode(place)
    if mode in SPOKEN:
        parts.append(SPOKEN[mode])
    if place_note(frame.settings.place_notes, conn.profile.id, place):
        parts.append("it has a note, /channelnote says it")
    if is_pinned(frame, conn, place):
        parts.append("a favourite")
    if not conn.connected:
        parts.append("not connected")
    say(", ".join(parts) + ".")


def old_topic(frame: MainFrame) -> None:
    """/oldtopic."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    found = conn.topic_changes.get(irc_lower(conn.channel))
    if found is None:
        say(f"The topic of {conn.channel} has not changed since you joined.")
        return
    when, who, old = found
    ago = how_long(time.time() - when)
    before = f"the topic was: {old}" if old else "there was no topic"
    say(f"Before {who} changed it {ago} ago, {before}")


def topic_choices(kept: list[tuple[float, str, str]], now: float) -> list[str]:
    """/topics lines, newest first: "bob, 3 minutes ago: Welcome"."""
    lines = []
    for when, who, topic in reversed(kept):
        said = topic or "(no topic)"
        lines.append(f"When you joined: {said}" if not who else f"{who}, {how_long(now - when)} ago: {said}")
    return lines


def topics(frame: MainFrame) -> None:
    """/topics: every topic of the channel you are in since you joined (release 4.27).
    Enter on one copies it."""
    import wx

    from simple_irc.ui import links_support

    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first.")
        return
    kept = conn.topic_history.get(irc_lower(conn.channel), [])
    if not kept:
        say(f"The topic of {conn.channel} has not changed since you joined.")
        return
    lines = topic_choices(kept, time.time())
    dialog = wx.SingleChoiceDialog(
        frame, f"Topics of {conn.channel}, newest first. Enter copies one.", "Topics", lines
    )
    try:
        if dialog.ShowModal() != wx.ID_OK:
            return
        chosen = list(reversed(kept))[dialog.GetSelection()][2]
    finally:
        dialog.Destroy()
        frame.input_box.SetFocus()
    if links_support.copy_to_clipboard(chosen):
        say("Copied the topic.")
    else:
        say("The clipboard is busy. Try again.")


def pin(frame: MainFrame, command: str, argument: str) -> None:
    """/pin, /unpin and /pinned."""
    say = frame.review.speak_now
    if command == "pinned":
        if argument.strip().lower() == "next":
            step(frame)
        else:
            listed(frame)
        return
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    place = conn.channel
    key = (conn.profile.id, irc_lower(place))
    pinned = tuple(item for item in frame.settings.pinned if (item[0], item[1]) != key)
    if command == "unpin":
        if len(pinned) == len(frame.settings.pinned):
            say(f"{place} is not a favourite.")
            return
        frame.change_settings(pinned=pinned)
        say(f"{place} is no longer a favourite.")
        return
    if len(pinned) < len(frame.settings.pinned):
        say(f"{place} is already a favourite. /unpin stops.")
        return
    if len(pinned) >= MAX_PINNED:
        say(f"You have {MAX_PINNED} favourites, the most there can be. /unpin one first.")
        return
    frame.change_settings(pinned=(*pinned, (*key, "pin")))
    say(f"{place} is a favourite. Alt+Shift+P goes from one favourite to the next.")


def open_pins(frame: MainFrame) -> list[tuple[ServerConnection, str]]:
    """Your favourites that are open now, in the order you pinned them: (server, place as named)."""
    found = []
    for server, place, _ in frame.settings.pinned:
        conn = next((c for c in frame.connections if c.profile.id == server), None)
        name = conn.find_place(place) if conn is not None else None
        if conn is not None and name:
            found.append((conn, name))
    return found


def listed(frame: MainFrame) -> None:
    say = frame.review.speak_now
    if not frame.settings.pinned:
        say("You have no favourites. /pin makes the channel you are in one.")
        return
    names = []
    for server, place, _ in frame.settings.pinned:
        conn = next((c for c in frame.connections if c.profile.id == server), None)
        name = (conn.find_place(place) if conn is not None else None) or place
        names.append(f"{name} on {conn.name}" if conn is not None and len(frame.connections) > 1 else name)
    say(f"{len(names)} favourite{'' if len(names) == 1 else 's'}: {', '.join(names)}.")


def step(frame: MainFrame) -> None:
    """Alt+Shift+P: the next open favourite after the one you are in."""
    say = frame.review.speak_now
    found = open_pins(frame)
    if not found:
        say("None of your favourites is open. /pin makes the channel you are in one.")
        return
    conn = frame.servers.active
    here = (conn, irc_lower(conn.channel or "")) if conn is not None else None
    keys = [(c, irc_lower(name)) for c, name in found]
    index = (keys.index(here) + 1) % len(found) if here in keys else 0
    target, name = found[index]
    if len(found) == 1 and here in keys:
        say(f"{name} is your only open favourite.")
        return
    if target is not frame.servers.active:
        frame.servers.active = target
    target.switch_to(name)
    frame.buffers.follow()
    say("Now talking in " + frame.places.where(target, name) + ".")
