"""Registering through the server itself (release 3.15): IRCv3 account
registration (draft/account-registration).

/register (register_dialog.py) has always sent your email and password to
NickServ. With "Register nicknames the server's own way" ticked (Window tab),
and on a server that offers it, it sends REGISTER instead, and the server
answers in a standard way the program understands:

  REGISTER SUCCESS account :text               done
  REGISTER VERIFICATION_REQUIRED account :text a code was sent, usually by email
  VERIFY SUCCESS account :text                 the code was right
  FAIL REGISTER code ... :text, FAIL VERIFY code ... :text   it could not

The code is given with /verify code, which sends VERIFY account code.

The capability is not asked for: the server listing it is enough to use it."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CAPS = ("draft/account-registration", "account-registration")
VERIFY_USAGE = "Usage: /verify code, with the code the server sent you, usually by email."
NOTHING_TO_VERIFY = "There is no registration waiting for a code on this server."


def offered(conn: ServerConnection) -> bool:
    """Whether to register the server's own way: ticked, and the server offers it."""
    return conn.frame.settings.account_registration and any(name in conn.caps.offered for name in CAPS)


def register_line(email: str, password: str) -> str:
    """REGISTER for the nickname you have now (*)."""
    return f"REGISTER * {email} {password}"


def finished(text: str) -> str:
    return text if text[-1:] in ".!?" else text + "."


def describe(command: str, params: tuple[str, ...]) -> tuple[str, bool] | None:
    """What a REGISTER or VERIFY answer says, and whether a code is now wanted. None
    for something not understood."""
    if len(params) < 2:
        return None
    result, account = params[0].upper(), params[1]
    text = params[2] if len(params) > 2 else ""
    said = f" The server said: {finished(text)}" if text else ""
    if command == "REGISTER" and result == "SUCCESS":
        return f"Registered the account {account}.{said}", False
    if command == "REGISTER" and result == "VERIFICATION_REQUIRED":
        return (
            f"Almost registered: the server sent a code to check, usually to your email. "
            f"Type /verify and the code to finish registering {account}.{said}",
            True,
        )
    if command == "VERIFY" and result == "SUCCESS":
        return f"Your account {account} is checked, and registered.{said}", False
    return None


def fail_line(command: str, params: tuple[str, ...]) -> str:
    """FAIL REGISTER or FAIL VERIFY, said in plain words."""
    text = params[-1] if len(params) > 2 else ""
    if not text:
        text = (params[1] if len(params) > 1 else "no reason given").replace("_", " ").lower()
    doing = "register" if command == "REGISTER" else "check the code"
    return f"Could not {doing}: {finished(text)}"
