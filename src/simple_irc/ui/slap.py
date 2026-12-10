"""The old IRC joke (/slap, release 4.14).

/slap bob              in the channel you are in, as an action:
                       "* Apple slaps bob around a bit with a large trout"
/slap words hugs       your own words instead; {nick} in them places the
                       name, else it goes at the end; /slap words off goes back"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import save_settings
from simple_irc.ui.now_playing import clean_words

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

DEFAULT_WORDS = "slaps {nick} around a bit with a large trout"


def slap_text(nick: str, words: str = "") -> str:
    """The action sent for /slap nick."""
    words = clean_words(words) or DEFAULT_WORDS
    return words.replace("{nick}", nick) if "{nick}" in words else f"{words} {nick}"


def set_words(frame: MainFrame, text: str) -> None:
    """/slap words [text, or off]."""
    say = frame.review.speak_now
    current = clean_words(frame.settings.slap_words)
    if not text:
        shown = current or DEFAULT_WORDS
        say(f"/slap bob says: {slap_text('bob', shown)}. /slap words and your own words changes it.")
        return
    words = "" if text.lower() == "off" else clean_words(text)
    frame.settings = replace(frame.settings, slap_words=words)
    told = f"/slap bob will say: {slap_text('bob', words)}."
    say(told if save_settings(frame.settings) else told + " This could not be saved.")


def slap(frame: MainFrame, argument: str) -> None:
    """/slap nick, or /slap words ..."""
    say = frame.review.speak_now
    first, _, rest = argument.strip().partition(" ")
    if first.lower() == "words":
        set_words(frame, rest.strip())
        return
    if not first or rest.strip():
        say("Usage: /slap and a nickname, such as /slap bob; /slap words changes what it says.")
        return
    conn = frame.servers.active
    if conn is None or not conn.connected or not conn.channel:
        say("You are not in a channel.")
        return
    text = slap_text(first, frame.settings.slap_words)
    conn.send_chat(conn.channel, text, action=True)
    own = "* " + conn.nick + " " + text
    conn.show_own(conn.channel_label(conn.channel, own), conn.channel, own)
