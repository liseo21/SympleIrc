"""The list of well-known networks (release 2.2), offered the first time the
program runs and by "Add from the list of networks" on the Servers tab.

Every server is connected to securely, with its certificate checked
(server_connection.open_stream), so only networks that allow that are here.
On 6 December 2026 EFnet, IRCnet, Undernet and QuakeNet did not (a certificate
that did not match its address, or no secure port), so they are left out.

Network addresses change now and then: this is the only place to update."""

from dataclasses import dataclass

from simple_irc.settings.settings_store import ServerProfile


@dataclass(frozen=True)
class Network:
    name: str  # the server's name in the program, such as Libera
    title: str  # what the network calls itself, such as Libera.Chat
    address: str
    port: int  # a secure port
    about: str  # a few words about it
    channel: str  # a channel to start in: the network's own, for help and news

    def describe(self) -> str:
        """How it reads in a list: "Libera.Chat: the biggest network for ..."."""
        return f"{self.title}: {self.about}"

    def profile(self, nick: str, channels: str = "") -> ServerProfile:
        """A new server for this network. It has no id yet."""
        return ServerProfile(
            name=self.name, server=self.address, port=self.port, nick=nick, channels=channels
        )


NETWORKS: tuple[Network, ...] = (
    Network(
        "Libera",
        "Libera.Chat",
        "irc.libera.chat",
        6697,
        "the biggest network, for free software and open source projects and much else",
        "#libera",
    ),
    Network(
        "OFTC", "OFTC", "irc.oftc.net", 6697, "the network of Debian, Tor and other free software", "#oftc"
    ),
    Network(
        "Rizon", "Rizon", "irc.rizon.net", 6697, "a big network for general chat, anime and gaming", "#rizon"
    ),
    Network(
        "DALnet",
        "DALnet",
        "irc.dal.net",
        6697,
        "one of the oldest networks, for friendly chat on all sorts of topics",
        "#dalnet",
    ),
    Network(
        "EsperNet",
        "EsperNet",
        "irc.esper.net",
        6697,
        "for gaming communities, Minecraft especially",
        "#esper",
    ),
    Network(
        "hackint",
        "hackint",
        "irc.hackint.org",
        6697,
        "for hackers and makers, and the Chaos Computer Club",
        "#hackint",
    ),
)
