"""Saved phrases (release 3.35).

  /phrase add Hello everyone, welcome!   saves a phrase
  /phrase add hi = Hello everyone        saves one with a name, hi
  /phrase                                says them, numbered
  /phrase 2, or /phrase hi               puts that phrase in the typing box,
                                         ready to change or send with Enter
  /phrase remove 2                       takes one away

Alt+Shift+1 to Alt+Shift+9 put phrases 1 to 9 in the typing box. They are kept
in the settings.

Fill-in words (release 6.8): {name} becomes whoever sent the message you are on,
or else whoever last spoke where you are; {channel} the channel you are in; and
{me} your nickname. A word with nothing to put in is left as it is."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import MAX_PHRASE_TEXT, MAX_PHRASES

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /phrase add and words saves a phrase, or /phrase add name = words for one with a name. "
    "/phrase and a number or name puts it in the typing box, /phrase remove and a number takes it away, "
    "and /phrase on its own says them."
)


def described(number: int, name: str, text: str) -> str:
    return f"{number}, {name}: {text}" if name else f"{number}, {text}"


def filled_in(frame: MainFrame, text: str) -> str:
    """text with {name}, {channel} and {me} put in, where they are known."""
    conn = frame.servers.active
    words = {
        "{name}": frame.review.who_here(),
        "{channel}": conn.channel if conn is not None else "",
        "{me}": conn.nick if conn is not None else "",
    }
    for word, value in words.items():
        if value:
            text = text.replace(word, value)
    return text


def find(phrases: tuple[tuple[str, str], ...], word: str) -> int | None:
    """The index of the phrase with this number or name, or None."""
    if word.isdigit():
        index = int(word) - 1
        return index if 0 <= index < len(phrases) else None
    return next((i for i, (name, _) in enumerate(phrases) if name and name.lower() == word.lower()), None)


def command(frame: MainFrame, argument: str) -> None:
    """/phrase."""
    say = frame.review.speak_now
    phrases = frame.settings.phrases
    argument = argument.strip()
    first, _, rest = argument.partition(" ")
    first = first.lower()
    rest = " ".join(rest.split())
    if not argument:
        if not phrases:
            say("You have no saved phrases. /phrase add and words saves one.")
            return
        listed = ". ".join(described(n, name, text) for n, (name, text) in enumerate(phrases, 1))
        say(f"{len(phrases)} phrases: {listed}. Alt+Shift and a number puts one in the typing box.")
        return
    if first == "add":
        name, equals, text = rest.partition("=")
        name, text = name.strip(), text.strip()
        if not equals:
            name, text = "", rest
        elif " " in name:
            name, text = "", rest  # an = inside the phrase itself
        if not text:
            say(USAGE)
            return
        if len(phrases) >= MAX_PHRASES:
            say(f"You have {MAX_PHRASES} phrases already. /phrase remove and a number takes one away.")
            return
        if name and find(phrases, name) is not None:
            say(f"A phrase is already called {name}.")
            return
        text = text[:MAX_PHRASE_TEXT]
        saved = frame.change_settings(phrases=(*phrases, (name, text)))
        number = len(phrases) + 1
        told = (
            f"Saved as phrase {number}" + (f", {name}" if name else "") + f". Alt+Shift+{number} puts it in."
        )
        say(told if saved else told + " This could not be saved.", as_written=True)
        return
    if first == "remove":
        index = find(phrases, rest)
        if index is None:
            say(f"There is no phrase {rest}. /phrase says them.")
            return
        kept = phrases[:index] + phrases[index + 1 :]
        saved = frame.change_settings(phrases=kept)
        told = f"Took away: {phrases[index][1]}"
        say(told if saved else told + " This could not be saved.", as_written=True)
        return
    if rest:
        say(USAGE)
        return
    index = find(phrases, first)
    if index is None:
        say(
            f"There is no phrase {first}. /phrase says them." if phrases else "You have no saved phrases yet."
        )
        return
    text = filled_in(frame, phrases[index][1])
    box = frame.input_box
    box.ChangeValue(text)
    box.SetInsertionPointEnd()
    box.SetFocus()
    say(text, as_written=True)
