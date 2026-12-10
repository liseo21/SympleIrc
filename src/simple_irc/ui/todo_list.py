"""Your own to-do list (/todo, release 4.8), kept between runs.

/todo              reads the list, numbered
/todo buy milk     adds an item at the end
/todo done 2       crosses off item 2; /todo done all empties the list"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from simple_irc.settings.settings_store import MAX_TODOS, clean_todos, save_settings

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame


def todo(frame: MainFrame, argument: str) -> None:
    """/todo [words, or done and a number or all]."""
    say = frame.review.speak_now
    text = " ".join(argument.split())
    items = list(frame.settings.todos)
    if not text:
        if not items:
            say("Your to-do list is empty. /todo and words adds them.")
            return
        listed = "; ".join(f"{number}, {item}" for number, item in enumerate(items, 1))
        say(f"{len(items)} thing{'' if len(items) == 1 else 's'} to do: {listed}.", as_written=True)
        return
    first, _, rest = text.partition(" ")
    if first.lower() == "done":
        if rest.lower() == "all":
            if not items:
                say("Your to-do list is already empty.")
                return
            told = f"Crossed off all {len(items)}. Your to-do list is empty."
            items = []
        elif rest.isdigit() and 1 <= int(rest) <= len(items):
            gone = items.pop(int(rest) - 1)
            left = len(items)
            told = f"Crossed off {gone}. {left} left." if left else f"Crossed off {gone}. Nothing left to do."
        else:
            say(
                f"Give the number of one to cross off, from 1 to {len(items)}."
                if items
                else "Nothing to cross off."
            )
            return
    else:
        if len(items) >= MAX_TODOS:
            say(f"Your to-do list is full, at {MAX_TODOS}. Cross some off first.")
            return
        items.extend(clean_todos([text]))
        told = f"Added, number {len(items)}: {items[-1]}"
    frame.settings = replace(frame.settings, todos=tuple(items))
    say(told if save_settings(frame.settings) else told + " This could not be saved.", as_written=True)
