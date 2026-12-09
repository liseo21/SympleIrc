"""People's profiles (release 3.18): a few lines each person can set about
themselves, such as their pronouns or a status, kept by servers that offer IRCv3
metadata (draft/metadata-2).

Only asked for with "Show people's profiles" ticked (Window tab). Then:
  /profile name       asks the server for their profile, said as one line
  /myprofile          says your own
  /myprofile pronouns she/her   sets one of yours; with nothing after the
                      key, it is cleared

The program subscribes to the keys below, so when someone you share a channel
with changes one, you hear it. What arrives while joining (in a batch) is only
kept, not said, so a busy channel is not read out at once.

The server's answers:
  761 RPL_KEYVALUE    you, target, key, visibility, value
  766 RPL_KEYNOTSET   you, target, key, text
  FAIL METADATA KEY_NOT_SET target key :text   (the newer way to say 766)
  METADATA target key visibility [value]       a change, from a subscription"""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

CAPS = ("draft/metadata-2",)
# The keys shown, in order, with how each is said.
KEYS = ("display-name", "pronouns", "status", "homepage")
NAMES = {"display-name": "display name", "pronouns": "pronouns", "status": "status", "homepage": "homepage"}
# What you may type for a key in /myprofile.
TYPED_KEYS = {
    "name": "display-name",
    "displayname": "display-name",
    "display-name": "display-name",
    "pronouns": "pronouns",
    "status": "status",
    "homepage": "homepage",
    "website": "homepage",
}
MAX_VALUE = 300  # longer values are cut, so one line stays readable
OFF = "Profiles are off. Switch them on in settings, Window tab: Show people's profiles (Alt+P)."
NOT_OFFERED = "This server has no profiles (IRCv3 metadata)."
MY_USAGE = (
    "Usage: /myprofile says yours. /myprofile pronouns she/her, or status, name or homepage "
    "and what to say, sets one. A key with nothing after it clears it."
)


def describe(nick: str, values: dict[str, str]) -> str:
    """One line for someone's profile: "bob: pronouns he/him; status: fishing."."""
    parts = [f"{NAMES[key]} {values[key]}" for key in KEYS if values.get(key)]
    if not parts:
        return f"{nick} has no profile set."
    said = f"{nick}: " + "; ".join(parts)
    return said if said[-1:] in ".!?" else said + "."


def change_line(nick: str, key: str, value: str) -> str:
    """Someone changed one of theirs."""
    if not value:
        return f"{nick} cleared their {NAMES[key]}."
    said = f"{nick} set their {NAMES[key]}: {value}"
    return said if said[-1:] in ".!?" else said + "."


class Profiles:
    """What is known of people's profiles on one server, and what is being asked."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.known: dict[str, dict[str, str]] = {}  # irc_lower(nick) -> key -> value
        # Profiles being asked for: irc_lower(nick) -> (the name as typed, keys not yet answered).
        self.asking: dict[str, tuple[str, set[str]]] = {}
        self.setting: set[str] = set()  # your keys just set or cleared, to say when done

    # ---- what there is ---------------------------------------------------------

    def enabled(self) -> bool:
        return self.conn.caps.has(*CAPS)

    def problem(self) -> str | None:
        """Why profiles cannot be used now, or None."""
        if not self.conn.frame.settings.profiles:
            return OFF
        if not self.enabled():
            return NOT_OFFERED
        return None

    def forget(self) -> None:
        """A new connection: nothing known yet."""
        self.known.clear()
        self.asking.clear()
        self.setting.clear()

    def subscribe(self) -> None:
        """Ask to hear when people change these keys. Sent once welcomed, or when the
        ability is switched on while connected."""
        if self.conn.registered and self.enabled():
            self.conn.send_raw("METADATA * SUB " + " ".join(KEYS))

    def renamed(self, old: str, new: str) -> None:
        found = self.known.pop(irc_lower(old), None)
        if found is not None:
            self.known[irc_lower(new)] = found

    # ---- your commands -----------------------------------------------------------

    def ask(self, nick: str) -> None:
        """/profile name."""
        problem = self.problem()
        if problem:
            self.conn.add_message(problem, speak=True)
            return
        self.asking[irc_lower(nick)] = (nick, set(KEYS))
        self.known[irc_lower(nick)] = {}
        self.conn.send_raw(f"METADATA {nick} GET " + " ".join(KEYS))

    def mine(self, argument: str) -> None:
        """/myprofile: say yours, or set or clear one of them."""
        problem = self.problem()
        if problem:
            self.conn.add_message(problem, speak=True)
            return
        if not argument:
            self.ask(self.conn.nick)
            return
        typed, _, value = argument.partition(" ")
        key = TYPED_KEYS.get(typed.lower())
        if key is None:
            self.conn.add_message(MY_USAGE, speak=True)
            return
        value = value.strip()[:MAX_VALUE]
        self.setting.add(key)
        self.conn.send_raw(f"METADATA * SET {key}" + (f" :{value}" if value else ""))

    # ---- the server's answers ------------------------------------------------------

    def on_value(self, target: str, key: str, value: str) -> None:
        """761, or 766 / KEY_NOT_SET with value "": one key of someone's profile."""
        key = key.lower()
        if key not in NAMES:
            return
        found = self.known.setdefault(irc_lower(target), {})
        if value:
            found[key] = value
        else:
            found.pop(key, None)
        if irc_lower(target) == irc_lower(self.conn.nick) and key in self.setting:
            self.setting.discard(key)
            verb = "are" if key == "pronouns" else "is"
            self.conn.add_message(
                f"Your {NAMES[key]} {verb} now: {value}" if value else f"Your {NAMES[key]} {verb} cleared.",
                speak=True,
            )
            return
        asked = self.asking.get(irc_lower(target))
        if asked is None:
            return
        name, waiting = asked
        waiting.discard(key)
        if not waiting:
            del self.asking[irc_lower(target)]
            self.conn.add_message(describe(name, self.known.get(irc_lower(target), {})), speak=True)

    def on_change(self, target: str, key: str, value: str, batched: bool) -> None:
        """METADATA target key visibility [value]: a change someone made, or, in a batch,
        what is already set for people in a channel you joined."""
        key = key.lower()
        if key not in NAMES or not target or target[:1] in "#&*":
            return
        found = self.known.setdefault(irc_lower(target), {})
        if found.get(key, "") == value:
            return
        if value:
            found[key] = value
        else:
            found.pop(key, None)
        if batched or irc_lower(target) == irc_lower(self.conn.nick):
            return
        self.conn.events.about_someone(target, change_line(target, key, value[:MAX_VALUE]))

    def on_fail(self, params: tuple[str, ...]) -> bool:
        """FAIL METADATA code ...: True if it was handled here. KEY_NOT_SET is an answer
        (nothing set); anything else ends what was being asked for that person."""
        code = params[1].upper() if len(params) > 1 else ""
        target = params[2] if len(params) > 3 else ""
        if code == "KEY_NOT_SET" and len(params) > 4:
            self.on_value(target, params[3], "")
            return True
        if target:
            self.asking.pop(irc_lower(target), None)
        if code in ("KEY_INVALID", "KEY_NO_PERMISSION", "VALUE_INVALID", "LIMIT_REACHED"):
            self.setting.clear()
        return False
