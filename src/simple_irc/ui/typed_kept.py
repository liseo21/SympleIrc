"""Keeping what you typed between runs (release 8.7): with "Remember what I typed after the
program closes" ticked on the Keys tab, the lines Up and Down bring back are saved when the
program closes and are there again at the next start.

Commands that can carry a password or a private message are never kept, such as /msg,
/nickserv, /identify, /join (which can carry a channel password) and /quote."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

NEVER_KEPT = {
    "auth",
    "chanserv",
    "connect",
    "cs",
    "ctcp",
    "identify",
    "join",
    "login",
    "msg",
    "nickserv",
    "notice",
    "ns",
    "oper",
    "pass",
    "privmsg",
    "query",
    "quote",
    "raw",
    "register",
    "sasl",
    "server",
    "verify",
}


def keepable(line: str) -> bool:
    """Whether a typed line may be saved: not a command that can carry a secret."""
    if "password" in line.lower():
        return False
    if not line.startswith("/"):
        return True
    command = line[1:].split(maxsplit=1)[0].lower() if line[1:].split() else ""
    return command not in NEVER_KEPT


def load(frame: MainFrame) -> None:
    """Starting: put the kept lines back, if you chose that."""
    if frame.settings.keep_typed:
        frame.typing.shared.lines = list(frame.settings.typed_lines)


def save(frame: MainFrame) -> None:
    """Closing: keep the lines, if you chose that. Untick it and they are forgotten."""
    lines = (
        tuple(line for line in frame.typing.shared.lines if keepable(line))
        if frame.settings.keep_typed
        else ()
    )
    if lines != frame.settings.typed_lines:
        frame.change_settings(typed_lines=lines)
