"""Changing what you send before it goes: your own word fixes, with /autofix teh = the
(release 8.1), and a capital letter to start each message, if you ticked "Start the messages
I send with a capital letter" on the Keys tab (release 8.2)."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from simple_irc.settings import say_as

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import Settings
    from simple_irc.ui.main_window import MainFrame

USAGE = (
    "Usage: /autofix wrong = right, such as /autofix teh = the. "
    "/autofix remove teh takes one away, and /autofix on its own lists them."
)


def capital_first(text: str) -> str:
    """text starting with a capital letter. A web address at the start is left alone."""
    first = text.split(maxsplit=1)[0] if text.split() else ""
    if not first or "://" in first or first.lower().startswith("www."):
        return text
    at = len(text) - len(text.lstrip())
    return text[:at] + text[at].upper() + text[at + 1 :]


def fixed(settings: Settings, text: str) -> str:
    """What you typed, the way it is sent: with your fixes made, and a capital to start."""
    found = say_as.pattern(settings.auto_fixes)
    if found is not None:
        regex, right = found

        def fix(match: re.Match[str]) -> str:
            wrong = match.group(0)
            better = right.get(wrong.lower(), wrong)
            return better[:1].upper() + better[1:] if wrong[:1].isupper() else better  # Teh to The

        text = regex.sub(fix, text)
    if settings.capital_start:
        text = capital_first(text)
    return text


def autofix_command(frame: MainFrame, argument: str) -> None:
    """/autofix wrong = right, /autofix remove wrong, or /autofix to list them. Its answers
    are spoken as written, so you hear the words themselves."""

    def say(text: str) -> None:
        frame.review.speak_now(text, as_written=True)

    pairs = frame.settings.auto_fixes
    text = argument.strip()
    if not text:
        if not pairs:
            say("You have no fixes. /autofix teh = the fixes teh in every message you send.")
        else:
            listed = "; ".join(f"{wrong} to {right}" for wrong, right in pairs)
            say(f"{len(pairs)} fixed in what you send: {listed}.")
        return
    if text.lower().startswith("remove "):
        word = " ".join(text[len("remove ") :].split())
        if not any(w.lower() == word.lower() for w, _ in pairs):
            say(f"{word} is not on the list. /autofix lists them.")
            return
        saved = frame.change_settings(auto_fixes=say_as.with_pair(pairs, word, None))
        done = f"{word} is no longer fixed."
    else:
        pair = say_as.parse_line(text)
        if pair is None or not pair[1]:
            say(USAGE)
            return
        saved = frame.change_settings(auto_fixes=say_as.with_pair(pairs, *pair))
        done = f"{pair[0]} is now fixed to {pair[1]} in what you send."
    say(done if saved else done + " This could not be saved.")
