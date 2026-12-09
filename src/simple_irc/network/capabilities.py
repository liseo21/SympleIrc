"""IRCv3 capability negotiation (version 42): asking the server what it can do,
and switching on what this program uses.

Every connection starts with CAP LS 302, before NICK and USER. The server lists
what it can do; the program asks for the ones it wants (CAP REQ), signs you in
if you have a password or certificate (sasl_login.py), then says CAP END so
the server welcomes you. A server too old for any of this answers 421, or just
welcomes you, and connecting works as it always did.

Always asked for, as they change nothing you would notice except for the better:
  cap-notify     the server may add or take away abilities while you are connected
  server-time    each line carries the time it was really sent
  multi-prefix   every rank someone has, not only the highest
  away-notify    who is away, for the people list
  chghost        someone's address changing is not shown as leaving and coming back
  message-tags   extra details on messages, such as someone typing
  batch          lines that belong together, such as history
  chathistory    history can be asked for; nothing arrives until it is

Asked for only if you switched them on in settings:
  echo-message   your own messages come back from the server (Settings.echo_messages)
  read-marker    where you have read up to, shared with your other devices
                 (Settings.read_markers)
  soju.im/bouncer-networks  the networks on a soju bouncer (Settings.bouncers,
                 or a server added from that list, bouncer.py)
  draft/multiline  long and pasted messages as one message (Settings.multiline,
                 multiline.py, release 3.4)
  draft/message-redaction  deleting your messages, and hearing when others are
                 deleted (Settings.redaction, message_actions.py, release 3.6)
  draft/channel-rename  a channel the server renames keeps its window and your
                 choices (Settings.channel_renames, channel_rename.py, release 3.13)
  setname        change your real name while connected, and hear others change
                 theirs (Settings.real_names, release 3.16)
  account-notify people signing in to and out of their accounts
                 (Settings.account_notices, release 3.17)
  invite-notify  someone inviting another person to a channel you are in
                 (Settings.invite_notices, release 3.17)
  draft/metadata-2  people's profiles, such as pronouns and status
                 (Settings.profiles, profiles.py, release 3.18)

Account registration (release 3.15) needs nothing asked for: the server listing
it is enough (account_registration.py)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from simple_irc.network.bouncer import NETWORKS_CAP
from simple_irc.network.channel_rename import CAPS as RENAME_CAPS
from simple_irc.network.message_refs import REDACTION_CAPS
from simple_irc.network.multiline import CAP as MULTILINE_CAP
from simple_irc.network.profiles import CAPS as PROFILE_CAPS
from simple_irc.network.sasl_login import SignInStage

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.settings.settings_store import Settings

CAP_TIMEOUT = 20  # seconds to wait for the server to answer before carrying on
CORE = ("cap-notify", "server-time", "multi-prefix", "away-notify", "chghost", "message-tags", "batch")
CHATHISTORY = ("chathistory", "draft/chathistory")  # the finished name first, then the draft one
READ_MARKER = ("read-marker", "draft/read-marker")
ECHO = ("echo-message",)
MULTILINE = (MULTILINE_CAP,)
REDACTION = REDACTION_CAPS
RENAME = RENAME_CAPS
SETNAME = ("setname",)
ACCOUNT_NOTIFY = ("account-notify",)
INVITE_NOTIFY = ("invite-notify",)
PROFILES = PROFILE_CAPS


class Capabilities:
    """What one server can do, and what is switched on, for the current connection."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.offered: dict[str, str] = {}  # name -> value, as the server listed them
        self.enabled: set[str] = set()
        self.negotiating = False  # between CAP LS and CAP END
        self.listed = False  # the server's whole list has arrived
        self.waiting = 0  # requests not yet answered
        self.started = 0.0

    # ---- what is wanted, and what there is ----------------------------------------

    def choose(self, names: tuple[str, ...]) -> str | None:
        """The first of names the server offers."""
        return next((n for n in names if n in self.offered), None)

    def wanted(self) -> list[str]:
        """The abilities to ask for, of the ones the server offers."""
        settings = self.conn.frame.settings
        groups: list[tuple[str, ...]] = [(name,) for name in CORE]
        groups.append(CHATHISTORY)
        groups += [group for group, on in self.optional(settings) if on]
        if self.conn.bouncer.wants_networks_cap():
            groups.append((NETWORKS_CAP,))  # soju's networks (release 2.9)
        chosen = [self.choose(group) for group in groups]
        return [name for name in chosen if name]

    def has(self, *names: str) -> bool:
        """Whether any of names is switched on."""
        return any(name in self.enabled for name in names)

    # ---- negotiating ---------------------------------------------------------------

    def start(self) -> None:
        """Called as soon as the connection opens, before NICK and USER."""
        self.offered = {}
        self.enabled = set()
        self.negotiating = True
        self.listed = False
        self.waiting = 0
        self.started = time.time()
        self.conn.multiline.forget()
        self.conn.profiles.forget()
        self.conn.sign_in.start()
        self.conn.send_raw("CAP LS 302")

    def request(self, names: list[str]) -> None:
        self.waiting += 1
        self.conn.send_raw("CAP REQ :" + " ".join(names))

    def maybe_end(self) -> None:
        """Say CAP END once the list is in, every request is answered and signing in is done."""
        if (
            self.negotiating
            and self.listed
            and self.waiting <= 0
            and self.conn.sign_in.stage == SignInStage.DONE
        ):
            self.negotiating = False
            self.conn.bouncer.before_cap_end()
            self.conn.send_raw("CAP END")

    def on_cap(self, params: tuple[str, ...]) -> None:
        """The server's answers: (your name, LS, [*], the list), ACK, NAK, NEW or DEL."""
        sub = params[1].upper()
        names = params[-1].split() if len(params) > 2 else []
        if sub == "LS":
            for item in names:
                name, _, value = item.partition("=")
                self.offered[name.lower()] = value
            if (len(params) > 3 and params[2] == "*") or not self.negotiating or self.listed:
                return  # more to come, or a list asked for later
            self.listed = True
            wanted = self.wanted()
            if wanted:
                self.request(wanted)
            self.conn.sign_in.listed(self.offered)
            self.maybe_end()
        elif sub == "ACK":
            self.waiting -= 1
            for name in names:
                if name.startswith("-"):
                    self.enabled.discard(name[1:].lower())
                else:
                    self.enabled.add(name.lower())
            if any(name.lower() in PROFILES for name in names) and self.conn.registered:
                self.conn.profiles.subscribe()  # switched on while connected (release 3.18)
            self.conn.sign_in.acked([n.lower() for n in names])
            self.maybe_end()
        elif sub == "NAK":
            self.waiting -= 1
            self.conn.sign_in.refused([n.lower() for n in names])
            self.maybe_end()
        elif sub == "NEW":
            for item in names:
                name, _, value = item.partition("=")
                self.offered[name.lower()] = value
            new = [n for n in self.wanted() if n not in self.enabled and any(i.startswith(n) for i in names)]
            if new:
                self.request(new)
        elif sub == "DEL":
            for name in names:
                self.offered.pop(name.lower(), None)
                self.enabled.discard(name.lower())

    def sign_in_finished(self) -> None:
        self.maybe_end()

    def unknown(self) -> None:
        """421 for CAP: the server knows nothing of this. Carry on without it."""
        self.negotiating = False
        self.conn.sign_in.on_unknown_cap()

    def welcomed(self) -> None:
        self.negotiating = False

    def check_timeout(self) -> None:
        """Called now and then. A server that never finishes is not waited for."""
        self.conn.sign_in.check_timeout()
        if self.negotiating and time.time() - self.started > CAP_TIMEOUT:
            self.conn.log("Capability negotiation timed out")
            self.negotiating = False
            self.conn.send_raw("CAP END")

    def apply_settings(self) -> None:
        """Your settings changed: switch on or off what they decide, while connected."""
        if not self.conn.registered:
            return
        for group, on in self.optional(self.conn.frame.settings):
            name = self.choose(group)
            if name is None:
                continue
            if on and name not in self.enabled:
                self.request([name])
            elif not on and name in self.enabled:
                self.request(["-" + name])

    @staticmethod
    def optional(settings: Settings) -> list[tuple[tuple[str, ...], bool]]:
        """Each ability asked for only when a setting says so, and whether it does."""
        return [
            (ECHO, settings.echo_messages),
            (READ_MARKER, settings.read_markers),
            (MULTILINE, settings.multiline),
            (REDACTION, settings.redaction),
            (RENAME, settings.channel_renames),
            (SETNAME, settings.real_names),
            (ACCOUNT_NOTIFY, settings.account_notices),
            (INVITE_NOTIFY, settings.invite_notices),
            (PROFILES, settings.profiles),
        ]

    def describe(self) -> str:
        """What is switched on, for /caps."""
        if not self.enabled:
            if self.offered:
                return "This server offers IRCv3 abilities, but none the program uses are switched on."
            return "This server has no IRCv3 abilities switched on."
        return "IRCv3 abilities switched on: " + ", ".join(sorted(self.enabled)) + "."
