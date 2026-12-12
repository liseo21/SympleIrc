"""The slash commands that act on one server: joining and leaving channels,
nicknames, messages and kicks. The main window handles everything else."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from simple_irc.network import account_registration, known_certificates
from simple_irc.protocol.irc_protocol import irc_lower, parse_channels
from simple_irc.settings import say_as
from simple_irc.settings.settings_store import AWAY_SAID, BACK_SAID, BACK_STATS_SAID

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

# The commands handled here, each by the method of the same name. The main window
# passes these on to the active server.
CONNECTION_COMMANDS = (
    "join",
    "kick",
    "ban",
    "channel",
    "channels",
    "part",
    "nick",
    "msg",
    "me",
    "reconnect",
    "names",
    "topic",
    "whois",
    "away",
    "notice",
    "query",
    "close",
    "invite",
    "mode",
    "raw",
    "quote",
    "caps",
    "history",
    "ctcp",
    "version",
    "ping",
    "time",
    "dcc",
    "forgetcertificate",
    "servercertificate",
    "setname",  # release 3.16
    "verify",  # release 3.15
    "myprofile",  # release 3.18
    "amsg",  # release 4.52
)
# Commands a server's lines for after connecting may run (release 2.3): all but /reconnect,
# which would connect again for ever, /dcc, which can open a window, and /forgetcertificate,
# which would make a remembered certificate worthless.
CONNECT_ALLOWED = tuple(
    name for name in CONNECTION_COMMANDS if name not in ("reconnect", "dcc", "forgetcertificate")
)


def away_time(seconds: float) -> str:
    """How long you were away, in hours and minutes (release 4.91):
    "2 hours and 15 minutes", "1 minute", "less than a minute"."""
    minutes = int(seconds) // 60
    hours, minutes = divmod(minutes, 60)
    parts = [
        f"{count} {name}{'' if count == 1 else 's'}"
        for count, name in ((hours, "hour"), (minutes, "minute"))
        if count
    ]
    return " and ".join(parts) if parts else "less than a minute"


class ConnectionCommands:
    """Commands for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        # Each command is the method of the same name.
        self.table: dict[str, Callable[[str], None]] = {
            name: getattr(self, name) for name in CONNECTION_COMMANDS
        }

    def handle(self, command: str, argument: str) -> bool:
        """Run a command on this server. Returns True if it was one of ours."""
        run = self.table.get(command)
        if run is None:
            return False
        run(argument.strip())  # a script may pass only spaces, which is no argument at all
        return True

    def usage(self, text: str) -> None:
        self.conn.add_message(text, speak=True)

    def join(self, argument: str) -> None:
        if not argument:
            self.usage("Usage: /join #channel, or /join #channel password")
            return
        words = argument.split()
        channel = words[0]
        if channel[0] not in "#&":
            channel = "#" + channel
        key = words[1] if len(words) > 1 else ""
        if key:
            # Kept for joining again after a drop, and offered for saving once you are in.
            self.conn.channel_keys[irc_lower(channel)] = key
            self.conn.offer_keys[irc_lower(channel)] = key
        self.conn.pending_switch = channel.lower()
        self.conn.send_raw("JOIN " + channel + (" " + key if key else ""))

    def kick(self, argument: str) -> None:
        conn = self.conn
        parts = argument.split(None, 1)
        if not parts:
            self.usage("Usage: /kick name reason")
            return
        if not conn.channel:
            self.usage("You are not in a channel.")
            return
        reason = parts[1] if len(parts) > 1 else ""
        conn.send_raw("KICK " + conn.channel + " " + parts[0] + (" :" + reason if reason else ""))

    def ban(self, argument: str) -> None:
        """/ban name (release 2.8): bans them from the channel you are in, by nickname
        (name!*@*). A full mask, such as *!*@example.com, is used as it is."""
        found = self.in_a_channel(argument)
        if found is None:
            return
        channel, rest = found
        if not rest:
            self.usage("Usage: /ban name, or /ban #channel name")
            return
        who = rest.split()[0]
        mask = who if "!" in who or "@" in who else f"{who}!*@*"
        self.conn.send_raw(f"MODE {channel} +b {mask}")

    def channel(self, argument: str) -> None:
        conn = self.conn
        if not argument:
            self.usage("Usage: /channel name")
            return
        word = argument.split()[0]
        found = conn.find_place(word)  # a conversation's name, as typed
        if found is None:
            wanted = parse_channels(argument)[0]
            found = conn.find_place(wanted)
        if found is None:  # part of a name, such as py for #python (release 5.8)
            part = irc_lower(word.lstrip("#&"))
            matches = [name for name in [*conn.joined, *conn.queries] if part and part in irc_lower(name)]
            if len(matches) == 1:
                found = matches[0]
            elif matches:
                self.usage(f"{len(matches)} have {word} in their names: {', '.join(matches)}.")
                return
            else:
                self.usage("You are not in " + parse_channels(argument)[0] + ".")
                return
        conn.switch_to(found)
        conn.add_message("Now talking in " + found + ".", speak=True)

    def channels(self, argument: str) -> None:
        conn = self.conn
        if not conn.joined and not conn.queries:
            self.usage("You are not in any channel.")
            return
        parts = []
        if conn.joined:
            parts.append("You are in " + ", ".join(conn.joined) + ".")
        if conn.queries:
            parts.append("Private conversations with " + ", ".join(conn.queries) + ".")
        parts.append("Talking in " + (conn.channel or "none") + ".")
        conn.add_message(" ".join(parts), speak=True)

    def part(self, argument: str) -> None:
        channel = argument or self.conn.channel
        if not channel:
            self.usage("You are not in a channel.")
            return
        self.conn.send_raw("PART " + channel)

    def nick(self, argument: str) -> None:
        if not argument:
            self.usage("Usage: /nick newname")
            return
        self.conn.send_raw("NICK " + argument.split()[0])

    def msg(self, argument: str) -> None:
        target, _, message = argument.partition(" ")
        if not target or not message.strip():
            self.usage("Usage: /msg name message")
            return
        self.conn.send_chat(target, message.strip())
        conn = self.conn
        conn.show_own("You to " + target + ": " + message.strip(), target, f"{conn.nick}: {message.strip()}")
        conn.frame.spoke(conn, target)  # an answer, for Control+F5 and /sincemine (release 5.1)

    def amsg(self, argument: str) -> None:
        """/amsg back in 5 minutes: the message in every channel you are in on this server
        (release 4.52). Private conversations are left out."""
        conn = self.conn
        if not argument:
            self.usage("Usage: /amsg message, sent to every channel you are in on this server")
            return
        channels = [name for name in conn.joined if name[:1] in ("#", "&")]
        if not channels:
            self.usage("You are not in any channels on this server.")
            return
        for channel in channels:
            conn.send_chat(channel, argument)
            own = f"{conn.nick}: {argument}"
            conn.show_own(conn.channel_label(channel, "You: " + argument), channel, own)
        count = len(channels)
        conn.add_message(f"Sent to {count} channel{'s' if count != 1 else ''}.", speak=True)

    def me(self, argument: str) -> None:
        conn = self.conn
        if not conn.channel:
            self.usage("You are not in a channel.")
            return
        if not argument:
            self.usage("Usage: /me does something")
            return
        # Your /autofix fixes, as in messages (release 8.8). No capital: it follows your name.
        argument = say_as.fixed_words(conn.frame.settings.auto_fixes, argument)
        conn.send_chat(conn.channel, argument, action=True)
        own = "* " + conn.nick + " " + argument
        conn.show_own(conn.channel_label(conn.channel, own), conn.channel, own)
        conn.frame.spoke(conn, conn.channel)  # release 5.1

    def reconnect(self, argument: str) -> None:
        if not self.conn.running:
            self.usage("This server is not connected. Type /connect to connect it.")
        else:
            self.conn.request_reconnect("manual")

    def in_a_channel(self, argument: str) -> tuple[str, str] | None:
        """For commands that work on a channel: (channel, the rest). The channel is
        the one typed first, or else the one you are talking in."""
        first, _, rest = argument.partition(" ")
        if first[:1] in ("#", "&"):
            return first, rest.strip()
        channel = self.conn.channel
        if not channel or channel[:1] not in ("#", "&"):
            self.usage("You are not talking in a channel. Type the channel name too.")
            return None
        return channel, argument

    def names(self, argument: str) -> None:
        """/names [channel]: who is in the channel. Control+N lists them too."""
        found = self.in_a_channel(argument)
        if found is None:
            return
        channel = found[0]
        members = self.conn.members
        if not members.known(channel):
            self.usage("You are not in " + channel + ", so its names list is not known.")
            return
        people = members.names(channel)
        count = f"{len(people)} {'person' if len(people) == 1 else 'people'}"
        self.usage(f"{channel}, {count}: " + ", ".join(people) + ".")

    def topic(self, argument: str) -> None:
        """/topic asks for the topic. /topic text changes it, if you are allowed."""
        found = self.in_a_channel(argument)
        if found is None:
            return
        channel, text = found
        self.conn.send_raw("TOPIC " + channel + (" :" + text if text else ""))

    def whois(self, argument: str) -> None:
        if not argument:
            self.usage("Usage: /whois name")
            return
        self.conn.send_raw("WHOIS " + argument.split()[0])

    def ctcp(self, argument: str) -> None:
        """/ctcp name request [more]: ask someone something, such as /ctcp bob CLIENTINFO."""
        words = argument.split(None, 2)
        if len(words) < 2:
            self.usage("Usage: /ctcp name request, such as /ctcp bob version")
            return
        self.conn.ctcp.ask(words[0], words[1], words[2] if len(words) > 2 else "")

    def ask_someone(self, verb: str, argument: str) -> None:
        """/version, /ping and /time: with no name, the person you are talking to privately."""
        conn = self.conn
        name = argument.split()[0] if argument else ""
        if not name and conn.channel and not conn.channel.startswith(("#", "&")):
            name = conn.channel
        if not name:
            self.usage(f"Usage: /{verb.lower()} name")
            return
        conn.ctcp.ask(name, verb)

    def version(self, argument: str) -> None:
        """/version name: which client they use."""
        self.ask_someone("VERSION", argument)

    def ping(self, argument: str) -> None:
        """/ping name: how long their answer takes to come back."""
        self.ask_someone("PING", argument)

    def time(self, argument: str) -> None:
        """/time name: the time where they are."""
        self.ask_someone("TIME", argument)

    def dcc(self, argument: str) -> None:
        """/dcc: file transfers and direct chats (dcc.py).
        /dcc on its own lists them. /dcc send name [file], /dcc chat name,
        /dcc accept [number or name], /dcc close [number or name]."""
        conn = self.conn
        action, _, rest = argument.partition(" ")
        action, rest = action.lower(), rest.strip()
        if action in ("", "list"):
            lines = conn.dcc.listing()
            if not lines:
                note = "" if conn.frame.settings.dcc else " They are off in settings, on the DCC tab."
                self.usage("No file transfers or direct chats." + note)
                return
            for line in lines[:-1]:
                conn.add_message(line)
            conn.add_message(lines[-1], speak=True)
        elif action == "send":
            name, _, file = rest.partition(" ")
            name = name or self.partner()
            if not name or name.startswith(("#", "&")):
                self.usage("Usage: /dcc send name, then choose the file, or /dcc send name file")
                return
            file = file.strip().strip('"') or conn.frame.choose_file(f"Choose a file to send to {name}")
            if file:
                conn.dcc.offer_file(name, Path(file))
        elif action == "chat":
            name = rest.split()[0] if rest else self.partner()
            if not name or name.startswith(("#", "&")):
                self.usage("Usage: /dcc chat name")
                return
            conn.dcc.offer_chat(name)
        elif action in ("accept", "get"):
            conn.dcc.accept(rest)
        elif action in ("close", "decline", "cancel"):
            conn.dcc.close_command(rest)
        else:
            self.usage(
                "Usage: /dcc to list, /dcc send name, /dcc chat name, /dcc accept or /dcc close, "
                "with a number or name to choose which."
            )

    def partner(self) -> str:
        """The person you are talking to privately, if you are."""
        place = self.conn.channel or ""
        return place.lstrip("=") if place and not place.startswith(("#", "&")) else ""

    def away(self, argument: str) -> None:
        """/away reason marks you away. /away on its own marks you back. Either way,
        auto-away (auto_away.py) leaves this server alone until /away on its own."""
        was_away = self.conn.away_by_hand
        was_reason, since = self.conn.away_reason, self.conn.away_since
        if argument and not was_away:
            self.conn.away_since = time.monotonic()
        self.conn.away_by_hand = bool(argument)
        self.conn.away_reason = argument  # for the away reply (release 3.34)
        self.conn.away_until = 0.0  # /away by hand ends an /awayfor (release 3.96)
        self.conn.auto_away = self.conn.auto_back = False
        self.conn.send_raw("AWAY :" + argument if argument else "AWAY")
        if argument or was_away:
            away_for = time.monotonic() - since if was_away and not argument else 0.0
            self.announce_away(argument, was_reason, away_for)

    def announce_away(self, reason: str, was_reason: str = "", away_for: float = 0.0) -> None:
        """Tell the channels you are in that you went away, or came back, if you chose
        that (release 4.90): "* Apple is now away: sleeping". Only /away and /awayfor
        do this; going away by yourself after some idle minutes never does."""
        settings = self.conn.frame.settings
        if not settings.away_announce:
            return
        if reason:
            said = (settings.away_said or AWAY_SAID).replace("{reason}", reason)
        else:
            said = settings.back_said or (BACK_STATS_SAID if settings.back_stats else BACK_SAID)
            said = said.replace("{reason}", was_reason or "away").replace("{time}", away_time(away_for))
        said = " ".join(said.split())
        if not said:
            return
        for channel in list(self.conn.joined):
            self.conn.send_chat(channel, said, action=True)
            own = "* " + self.conn.nick + " " + said
            self.conn.show_own(self.conn.channel_label(channel, own), channel, own)

    def notice(self, argument: str) -> None:
        target, _, text = argument.partition(" ")
        if not target or not text.strip():
            self.usage("Usage: /notice name message")
            return
        self.conn.send_chat(target, text.strip(), kind="NOTICE")
        conn = self.conn
        conn.show_own(
            "Notice to " + target + ": " + text.strip(), target, f"Notice from {conn.nick}: {text.strip()}"
        )

    def query(self, argument: str) -> None:
        """/query name [message]: talk privately with someone. Your typing goes to them."""
        conn = self.conn
        nick, _, text = argument.partition(" ")
        if not nick or nick[:1] in ("#", "&"):
            self.usage("Usage: /query name, or /query name message")
            return
        name = conn.open_query(nick.lstrip("@+%&~"))
        conn.switch_to(name)
        conn.add_message(
            f"Now talking privately with {name}. Type /close to end it, or /channel to go back.", speak=True
        )
        if text.strip():
            conn.send_chat(name, text.strip())
            conn.show_own("You to " + name + ": " + text.strip(), name, f"{conn.nick}: {text.strip()}")

    def close(self, argument: str) -> None:
        """/close [name]: end a private conversation."""
        conn = self.conn
        name = argument.split()[0] if argument else conn.channel
        if not name:
            self.usage("Usage: /close name")
            return
        if name[:1] in ("#", "&"):
            self.usage("That is a channel. Use /part to leave it.")
            return
        found = conn.find_place(name)
        if found is None:
            self.usage("You have no private conversation with " + name + ".")
            return
        conn.close_query(found)
        now = f" Now talking in {conn.channel}." if conn.channel else ""
        conn.add_message(f"Closed the conversation with {found}.{now}", speak=True)

    def invite(self, argument: str) -> None:
        nick, _, rest = argument.partition(" ")
        if not nick:
            self.usage("Usage: /invite name, or /invite name channel")
            return
        found = self.in_a_channel(rest.strip())
        if found is not None:
            self.conn.send_raw(f"INVITE {nick} {found[0]}")

    def mode(self, argument: str) -> None:
        """/mode shows the channel's modes. /mode +o bob (or /mode #channel +o bob)
        changes them. /mode with your own name changes yours."""
        first = argument.split()[0] if argument else ""
        if first and first[:1] not in ("#", "&", "+", "-"):
            self.conn.send_raw("MODE " + argument)  # a nickname, such as your own
            return
        found = self.in_a_channel(argument)
        if found is not None:
            channel, changes = found
            self.conn.send_raw("MODE " + channel + (" " + changes if changes else ""))

    def raw(self, argument: str) -> None:
        """/raw line (or /quote line) sends a line to the server exactly as typed."""
        if not argument:
            self.usage("Usage: /raw line, which sends the line to the server as it is.")
            return
        self.conn.send_raw(argument)
        self.conn.add_message("Sent to the server: " + argument)

    def quote(self, argument: str) -> None:
        self.raw(argument)

    def forgetcertificate(self, argument: str) -> None:
        """/forgetcertificate: forget this server's own certificate (release 3.2), so
        the next connection remembers the one it shows then."""
        profile = self.conn.profile
        if not profile.trust_own_certificate:
            self.usage(
                f"{profile.name} does not accept its own certificate, so nothing is remembered for it. "
                'Tick "Accept this server\'s own certificate" in its settings to use that.'
            )
        elif known_certificates.forget(profile.server, profile.port):
            self.usage(
                f"Forgot the certificate remembered for {profile.name}. The next connection "
                "remembers the one it shows then."
            )
        else:
            self.usage(f"No certificate is remembered for {profile.name} yet.")

    def servercertificate(self, argument: str) -> None:
        """/servercertificate: the fingerprint of the certificate this server showed
        (release 3.3), to check with its owner, and whether an authority vouches for it."""
        self.usage(self.conn.server_certificate())

    def setname(self, argument: str) -> None:
        """/setname words: your real name, changed while connected (IRCv3 setname, release 3.16)."""
        conn = self.conn
        if not conn.frame.settings.real_names:
            self.usage(
                "Changing your real name while connected is off. Switch it on in settings, "
                "Window tab: Let me change my real name (Alt+N)."
            )
        elif not conn.caps.has("setname"):
            self.usage("This server cannot change your real name while you are connected.")
        elif not argument:
            self.usage("Usage: /setname and your new real name.")
        else:
            conn.send_raw("SETNAME :" + argument)

    def verify(self, argument: str) -> None:
        """/verify code: finish registering, with the code the server sent (release 3.15)."""
        conn = self.conn
        if not conn.verifying:
            self.usage(account_registration.NOTHING_TO_VERIFY)
        elif not argument or len(argument.split()) != 1:
            self.usage(account_registration.VERIFY_USAGE)
        else:
            conn.send_raw(f"VERIFY {conn.verifying} {argument}")

    def myprofile(self, argument: str) -> None:
        """/myprofile: say, set or clear your profile (release 3.18, profiles.py)."""
        self.conn.profiles.mine(argument)

    def caps(self, argument: str) -> None:
        """/caps: which IRCv3 abilities are switched on for this server."""
        self.usage(self.conn.caps.describe())

    def history(self, argument: str) -> None:
        """/history [how many]: ask the server for the latest messages where you are talking."""
        conn = self.conn
        if argument and not (argument.isdigit() and 0 < int(argument) <= 1000):
            self.usage("Usage: /history, or /history and how many messages.")
            return
        if not conn.channel:
            self.usage("You are not in a channel or conversation.")
            return
        if conn.ask_history(conn.channel, int(argument) if argument else None, quiet=False):
            conn.add_message(f"Asking for the history of {conn.channel}.")
