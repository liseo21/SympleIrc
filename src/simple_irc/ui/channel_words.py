"""Mention words for one channel (release 3.24).

Words that count as mentions only in the channel you are in, as well as your
nickname and the words on the Speech tab that count everywhere. Kept in the
settings for each server and channel, and they follow a channel the server
renames.

  /channelwords                say this channel's words
  /channelwords tea, cake      add these (Control+Shift+F6 puts /channelwords in
                               the typing box)
  /channelwords remove tea     take one away
  /channelwords off            take them all away"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import clean_mention_words, place_words, with_place_words

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /channelwords and words separated by commas adds them for this channel. "
    "/channelwords remove and a word takes one away, /channelwords off takes them all away, "
    "and /channelwords on its own says them."
)


def command(frame: MainFrame, argument: str) -> None:
    """/channelwords."""
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.channel or conn.channel[:1] not in ("#", "&"):
        say("Go to a channel first: these words count as mentions only in one channel.")
        return
    server, channel = conn.profile.id, conn.channel
    words = place_words(frame.settings.place_mentions, server, channel)
    argument = argument.strip()
    lowered = argument.lower()
    if not argument:
        if words:
            say(f"In {channel}, these also count as mentions: {', '.join(words)}.")
        else:
            say(f"{channel} has no mention words of its own. /channelwords and words adds some.")
        return
    if lowered == "off":
        changed: tuple[str, ...] = ()
        done = f"{channel} has no mention words of its own now."
    elif lowered.startswith("remove "):
        gone = {word.lower() for word in clean_mention_words(argument[len("remove ") :])}
        changed = tuple(word for word in words if word.lower() not in gone)
        if changed == words:
            say(f"That is not one of {channel}'s words. /channelwords says them.")
            return
        done = (
            f"Taken away. {channel}'s words: {', '.join(changed)}."
            if changed
            else f"{channel} has none left."
        )
    else:
        added = clean_mention_words(argument)
        if not added:
            say(USAGE)
            return
        changed = clean_mention_words([*words, *added])
        done = f"In {channel}, these also count as mentions: {', '.join(changed)}."
    saved = frame.change_settings(
        place_mentions=with_place_words(frame.settings.place_mentions, server, channel, changed)
    )
    say(done if saved else done + " This could not be saved.")
