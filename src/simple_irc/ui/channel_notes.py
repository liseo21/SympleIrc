"""A note of your own for a channel (release 3.45).

  /channelnote ask about the meetup     saves a note for the channel or
                                        conversation you are in
  /channelnote                          says it
  /channelnote off                      takes it away

The note is said when you join that channel, and when you move to it, until
you take it away. Kept in the settings for each server and place, and it
follows a channel the server renames."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import MAX_PLACE_NOTE, place_note, with_place_note

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def command(frame: MainFrame, argument: str) -> None:
    """/channelnote."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel:
        say("Go to a channel or conversation first.")
        return
    server, place = conn.profile.id, conn.channel
    current = place_note(frame.settings.place_notes, server, place)
    text = " ".join(argument.split())
    if not text:
        if current:
            say(f"Your note for {place}: {current}", as_written=True)
        else:
            say(f"{place} has no note. /channelnote and words saves one.")
        return
    if text.lower() == "off":
        if not current:
            say(f"{place} has no note.")
            return
        saved = frame.change_settings(
            place_notes=with_place_note(frame.settings.place_notes, server, place, "")
        )
        told = f"Took away the note for {place}."
    else:
        text = text[:MAX_PLACE_NOTE]
        saved = frame.change_settings(
            place_notes=with_place_note(frame.settings.place_notes, server, place, text)
        )
        told = f"Saved. You will hear it when you join or go to {place}."
    say(told if saved else told + " This could not be saved.")
