"""A note of your own about a person (release 4.93).

  /personnote bob met at the meetup     saves a note about bob
  /personnote bob                       says it
  /personnote bob off                   takes it away
  /personnote                           says every note on this server
  /personnote here                      says the notes for the people in this
                                        channel (release 4.99)

The note is said the first time that person talks after the program starts.
Shift+F12, or /notethis, says the note for whoever sent the message you are
on. Kept in the settings for each server, by nickname."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.settings_store import MAX_PLACE_NOTE, place_note, with_place_note

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /personnote and a name and words saves a note about them, such as "
    "/personnote bob met at the meetup. /personnote bob says it, /personnote bob off "
    "takes it away, and /personnote on its own says them all."
)


def command(frame: MainFrame, argument: str) -> None:
    """/personnote."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None:
        say("Not connected.")
        return
    server = conn.profile.id
    notes = frame.settings.person_notes
    who, _, text = " ".join(argument.split()).partition(" ")
    if not who:
        here = [(name, note) for s, name, note in notes if s == server]
        if not here:
            say("No notes about people on this server. " + USAGE)
            return
        listed = ". ".join(f"{name}: {note}" for name, note in here)
        say(f"{len(here)} {'note' if len(here) == 1 else 'notes'}. {listed}.", as_written=True)
        return
    if who.lower() == "here" and not text:  # release 4.99: the people in this channel only
        channel = conn.channel or ""
        people = conn.members.channels.get(irc_lower(channel), {}) if channel[:1] in ("#", "&") else {}
        if not people:
            say("Go to a channel first: /personnote here says the notes for the people in it.")
            return
        here = [(name, note) for s, name, note in notes if s == server and irc_lower(name) in people]
        if not here:
            say(f"None of the people in {channel} have a note.")
            return
        listed = ". ".join(f"{name}: {note}" for name, note in here)
        say(f"{len(here)} in {channel} with a note. {listed}.", as_written=True)
        return
    current = place_note(notes, server, who)
    if not text:
        if current:
            say(f"Your note for {who}: {current}", as_written=True)
        else:
            say(f"No note for {who}. /personnote {who} and words saves one.")
        return
    if text.lower() == "off":
        if not current:
            say(f"No note for {who}.")
            return
        saved = frame.change_settings(person_notes=with_place_note(notes, server, who, ""))
        told = f"Took away the note for {who}."
    else:
        saved = frame.change_settings(person_notes=with_place_note(notes, server, who, text[:MAX_PLACE_NOTE]))
        conn.noted_people.discard(irc_lower(who))
        told = f"Saved. You will hear it the first time {who} talks."
    say(told if saved else told + " This could not be saved.")
