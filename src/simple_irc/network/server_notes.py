"""The server's warnings and notes (release 3.12).

Newer servers can answer with a short line of its own kind (IRCv3 "standard
replies"): FAIL when something could not be done, WARN for a warning, and NOTE
for anything else worth knowing. Each names the command it is about (or * for
none), a code, and words for people:

    FAIL NICK NICKNAME_RESERVED :That nickname is reserved
    WARN * ACCOUNT_REQUIRED :You will need an account soon
    NOTE * OPER_MESSAGE :The server restarts in ten minutes

Before this they were left unsaid. With "Say the server's warnings and notes"
ticked on the Window tab, they are shown and spoken, in plain words. A FAIL
about deleting a message is always said (message_actions.py, release 3.6)."""

from __future__ import annotations

KINDS = ("FAIL", "WARN", "NOTE")


def describe(kind: str, params: tuple[str, ...]) -> str:
    """The words to show for one FAIL, WARN or NOTE line, from its parameters."""
    command = params[0].upper() if params else "*"
    code = params[1] if len(params) > 1 else ""
    words = params[-1].strip() if len(params) > 2 else ""
    if not words:  # only a code: THE_CODE reads as "the code"
        words = code.replace("_", " ").lower() or "no reason given"
    about = "" if command in ("*", "") else f" {command}"
    if kind == "FAIL":
        head = f"The server could not do{about or ' that'}"
    elif kind == "WARN":
        head = f"Server warning{' about' + about if about else ''}"
    else:
        head = f"Server note{' about' + about if about else ''}"
    if words[-1:] not in ".!?":
        words += "."
    return f"{head}: {words}"
