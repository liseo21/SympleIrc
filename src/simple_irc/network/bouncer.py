"""Bouncers (release 2.9): ZNC and soju, which stay connected for you.

All of it is off until you tick "Bouncers" in settings (Window tab), so
nothing changes for anyone not using one:

- The messages a bouncer plays back when you connect are shown as history,
  not spoken one by one, and then said as one line: "112 messages played
  back in #python". F9 and the review keys read them. ZNC sends them in an
  IRCv3 batch (znc.in/playback), or older versions between "Buffer
  Playback..." and "Playback Complete." from ***.
- ZNC's *status (and its other *modules) answer as server messages, not as
  a private conversation.
- soju's network list (IRCv3 soju.im/bouncer-networks): /bouncer lists the
  networks on the bouncer, and /bouncer add name adds one as a server of its
  own, connected through the same bouncer. That server binds to its network
  as it connects (BOUNCER BIND), before CAP END."""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING

from simple_irc.protocol.irc_protocol import irc_lower

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.settings.settings_store import ServerProfile

NETWORKS_CAP = "soju.im/bouncer-networks"
NETWORKS_BATCH = "soju.im/bouncer-networks"
PLAYBACK_BATCHES = ("znc.in/playback",)
ZNC_HOST = "@znc.in"
MAX_NETWORKS = 100


def unescape(value: str) -> str:
    """An IRCv3 tag value: \\s is a space, \\: a semicolon, \\\\ a backslash."""
    out, chars = [], iter(value)
    for char in chars:
        if char != "\\":
            out.append(char)
            continue
        following = next(chars, "")
        out.append({"s": " ", ":": ";", "\\": "\\", "r": "\r", "n": "\n"}.get(following, following))
    return "".join(out)


def read_attributes(text: str) -> dict[str, str]:
    """ "name=Libera\\sChat;state=connected" -> {"name": "Libera Chat", "state": "connected"}."""
    found = {}
    for item in text.split(";"):
        key, _, value = item.partition("=")
        if key:
            found[key] = unescape(value)
    return found


def is_znc_module(prefix: str) -> bool:
    """*status!znc@znc.in, and ZNC's other modules, such as *controlpanel."""
    nick = prefix.split("!")[0]
    return nick.startswith("*") and nick != "***" and prefix.endswith(ZNC_HOST)


def is_znc_marker(prefix: str) -> bool:
    """***!znc@znc.in, which older ZNC uses around played-back messages."""
    return prefix.split("!")[0] == "***" and prefix.endswith(ZNC_HOST)


@dataclasses.dataclass
class BouncerNetwork:
    ident: str
    name: str
    state: str = ""
    host: str = ""

    def describe(self) -> str:
        state = {"connected": "connected", "connecting": "connecting", "disconnected": "not connected"}
        about = [part for part in (self.host, state.get(self.state, "")) if part]
        return self.name + (f" ({', '.join(about)})" if about else "")


class Bouncer:
    """One server's bouncer, if it is one."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.networks: dict[str, BouncerNetwork] = {}  # id -> network
        self.listing = False  # BOUNCER LISTNETWORKS asked, its answer not yet complete
        self.say_list = False  # say the list once it is in (/bouncer)
        self.playback: tuple[str, int] | None = None  # older ZNC: (where, how many so far)

    @property
    def on(self) -> bool:
        return self.conn.frame.settings.bouncers

    def wants_networks_cap(self) -> bool:
        return self.on or bool(self.conn.profile.bouncer_network)

    def has_networks(self) -> bool:
        return self.conn.caps.has(NETWORKS_CAP)

    # ---- connecting -------------------------------------------------------------

    def before_cap_end(self) -> None:
        """A server added from the bouncer's list binds to its network."""
        network = self.conn.profile.bouncer_network
        if network and self.has_networks():
            self.conn.send_raw(f"BOUNCER BIND {network}")

    def welcomed(self) -> None:
        self.networks = {}
        self.playback = None
        if self.has_networks() and not self.conn.profile.bouncer_network:
            self.ask(say=False)

    def ask(self, say: bool) -> None:
        self.listing = True
        self.say_list = say
        self.conn.send_raw("BOUNCER LISTNETWORKS")

    # ---- what the bouncer says --------------------------------------------------

    def on_line(self, params: list[str]) -> None:
        """BOUNCER NETWORK id attributes ("*" when it was removed)."""
        if len(params) < 3 or params[0].upper() != "NETWORK":
            return
        ident, text = params[1], params[2]
        if text == "*":
            self.networks.pop(ident, None)
            return
        attributes = read_attributes(text)
        old = self.networks.get(ident)
        if old is None and len(self.networks) >= MAX_NETWORKS:
            return
        network = old or BouncerNetwork(ident, ident)
        network.name = attributes.get("name", network.name) or ident
        network.state = attributes.get("state", network.state)
        network.host = attributes.get("host", network.host)
        self.networks[ident] = network

    def listed(self) -> None:
        """The end of the network list's batch."""
        if not self.listing:
            return
        self.listing = False
        say = self.say_list
        self.say_list = False
        self.conn.add_message(self.describe(), speak=say)

    def describe(self) -> str:
        if not self.networks:
            return "This bouncer has no networks."
        names = "; ".join(network.describe() for network in self.networks.values())
        count = len(self.networks)
        return (
            f"This bouncer has {count} network{'s' if count != 1 else ''}: {names}. "
            "Type /bouncer add and a name to add one as a server of its own."
        )

    def find(self, wanted: str) -> BouncerNetwork | None:
        for network in self.networks.values():
            if irc_lower(network.name) == irc_lower(wanted) or network.ident == wanted:
                return network
        return None

    def profile_for(self, network: BouncerNetwork, taken_names: list[str]) -> ServerProfile:
        """A server of its own for network, through this bouncer."""
        from simple_irc.settings.settings_store import new_profile_id

        profile = self.conn.profile
        taken = {name.lower() for name in taken_names}
        base = f"{profile.name} {network.name}"
        name, number = base, 2
        while name.lower() in taken:
            name = f"{base} {number}"
            number += 1
        return dataclasses.replace(
            profile,
            id=new_profile_id(),
            name=name,
            bouncer_network=network.ident,
            channels="",  # the bouncer joins them again itself
            connect_commands="",
        )

    # ---- played-back messages ---------------------------------------------------

    def marker(self, target: str, text: str) -> bool:
        """Older ZNC's "Buffer Playback..." and "Playback Complete." True if it was one."""
        if text.startswith("Buffer Playback"):
            self.playback = (target, 0)
            self.conn.replaying = target
            return True
        if text.startswith("Playback Complete"):
            self.finish_playback()
            return True
        return False

    def counted(self) -> None:
        """One message of older ZNC's playback."""
        if self.playback is not None:
            self.playback = (self.playback[0], self.playback[1] + 1)
            self.conn.replaying = self.playback[0]

    def finish_playback(self) -> None:
        if self.playback is None:
            return
        where, count = self.playback
        self.playback = None
        self.conn.replaying = None
        self.played_back(where, count)

    def played_back(self, where: str, count: int) -> None:
        many = "1 message" if count == 1 else f"{count} messages"
        self.conn.add_message(f"{many} played back in {where}.", speak=True, where=where)
