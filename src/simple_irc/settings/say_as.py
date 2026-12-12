"""How words are said (release 3.22): names and words you want spoken another
way, such as "xX_dragon_Xx" said as "dragon", or "ty" as "thank you".

Kept in the settings as (word, said as) pairs, and typed on the Speech tab one
to a line, "word = said as", or with /sayas. Only what is spoken changes (and
the braille display, which shows what is said); the messages, logs and
everything you copy keep the words as they were written. A word is matched
whole, in any case: "ty" changes "ty!" but not "type"."""

from __future__ import annotations

import re
from functools import lru_cache

MAX_SAY_AS = 200  # pairs kept
MAX_WORD = 100  # characters of each side
USAGE = (
    "Usage: /sayas word = how to say it. /sayas remove word takes one away, and /sayas on its own lists them."
)


def parse_line(line: str) -> tuple[str, str] | None:
    """ "word = said as" as a pair, or None if it is not one. The word is the part
    before the first =; what it is said as may be empty, to say nothing for it."""
    word, equals, said = line.partition("=")
    word, said = " ".join(word.split())[:MAX_WORD], " ".join(said.split())[:MAX_WORD]
    if not equals or not word:
        return None
    return word, said


def clean(raw: object) -> tuple[tuple[str, str], ...]:
    """The pairs from the settings file (a list of pairs), or as typed on the Speech tab
    (lines of "word = said as"). A word given twice keeps the last."""
    if isinstance(raw, str):
        found = [parse_line(line) for line in raw.splitlines()]
    elif isinstance(raw, list | tuple):
        found = [
            parse_line(f"{item[0]}={item[1]}")
            if isinstance(item, list | tuple) and len(item) == 2 and all(isinstance(p, str) for p in item)
            else None
            for item in raw
        ]
    else:
        return ()
    kept: dict[str, tuple[str, str]] = {}
    for pair in found:
        if pair is not None:
            kept.pop(pair[0].lower(), None)  # the newest goes last
            kept[pair[0].lower()] = pair
    return tuple(list(kept.values())[-MAX_SAY_AS:])


def as_text(pairs: tuple[tuple[str, str], ...]) -> str:
    """The pairs as typed on the Speech tab."""
    return "\n".join(f"{word} = {said}" for word, said in pairs)


def with_pair(pairs: tuple[tuple[str, str], ...], word: str, said: str | None) -> tuple[tuple[str, str], ...]:
    """pairs with word said as said, or taken away if said is None."""
    kept = tuple(pair for pair in pairs if pair[0].lower() != word.lower())
    return clean([*kept, (word, said)]) if said is not None else kept


@lru_cache(maxsize=8)
def pattern(pairs: tuple[tuple[str, str], ...]) -> tuple[re.Pattern[str], dict[str, str]] | None:
    """One pattern matching any of the words whole, longest first, and what each is said as."""
    if not pairs:
        return None
    words = sorted((word for word, _ in pairs), key=len, reverse=True)
    joined = "|".join(re.escape(word) for word in words)
    return re.compile(rf"(?<!\w)(?:{joined})(?!\w)", re.IGNORECASE), {w.lower(): s for w, s in pairs}


def apply(pairs: tuple[tuple[str, str], ...], text: str) -> str:
    """text with each word said the way you chose."""
    found = pattern(pairs)
    if found is None:
        return text
    regex, said = found
    return regex.sub(lambda match: said.get(match.group(0).lower(), match.group(0)), text)


def fixed_words(pairs: tuple[tuple[str, str], ...], text: str) -> str:
    """text with your /autofix fixes made (release 8.1): matched whole, in any case, and a
    word starting with a capital keeps it, so Teh becomes The."""
    found = pattern(pairs)
    if found is None:
        return text
    regex, right = found

    def fix(match: re.Match[str]) -> str:
        wrong = match.group(0)
        better = right.get(wrong.lower(), wrong)
        return better[:1].upper() + better[1:] if wrong[:1].isupper() else better

    return regex.sub(fix, text)


def shortened(text: str, words: int) -> str:
    """At most words words of text, then "and more" (release 3.40, /speakwords)."""
    parts = text.split()
    if words <= 0 or len(parts) <= words:
        return text
    return " ".join(parts[:words]) + ", and more"


def has_any(words: tuple[str, ...], text: str) -> bool:
    """Whether text has any of words, each matched whole and in any case (release 3.44)."""
    found = pattern(tuple((word, "") for word in words)) if words else None
    return found is not None and found[0].search(text) is not None
