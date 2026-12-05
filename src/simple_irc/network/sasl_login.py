"""Signing in to a server (SASL).

Some servers and channels only let you in once you have signed in to your
account. This happens while connecting, before you join any channel, so the
channels you join already know who you are. It is only used for a server that
has a password or a certificate saved. Without either, connecting works
exactly as before.

Two ways of signing in: with your certificate (EXTERNAL), which sends no
password at all, and with your login name and password (PLAIN). With a
certificate, that is tried first; if the server does not accept it and you
also have a password, the password is tried next."""

from __future__ import annotations

import base64
import time
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

LOGIN_TIMEOUT = 20  # seconds to wait for the server before carrying on without signing in
CHUNK = 400  # signing in sends the details in pieces of at most this many characters


class SignInStage(StrEnum):
    """How far signing in has got, on the current connection."""

    DONE = "done"  # finished, failed, or not wanted
    LISTING = "listing"  # asked the server what it can do
    REQUESTED = "requested"  # asked to sign in
    AUTHENTICATING = "authenticating"  # sending the login name and password


class SignIn:
    """Signing in while connecting, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.stage = SignInStage.DONE
        self.started = 0.0  # when the current attempt began
        self.offered: dict[str, str] = {}  # what the server said it can do
        self.mechanism = ""  # how we are signing in: "EXTERNAL" or "PLAIN"

    def wanted(self) -> bool:
        profile = self.conn.profile
        return bool(profile.password or profile.certificate)

    def choices(self) -> list[str]:
        """The ways to sign in that you have set up and the server accepts, best first.
        A server that does not list its ways is assumed to accept both."""
        listed = self.offered.get("sasl", "")
        accepted = listed.upper().split(",") if listed else ["EXTERNAL", "PLAIN"]
        profile = self.conn.profile
        mine = (["EXTERNAL"] if profile.certificate else []) + (["PLAIN"] if profile.password else [])
        return [m for m in mine if m in accepted]

    def login_name(self) -> str:
        """The name to sign in with. Not the current nickname, which may have
        changed to something like Apple_ if the nickname was taken."""
        profile = self.conn.profile
        return profile.account or profile.nick

    def start(self) -> None:
        """Called as soon as the connection opens, before NICK and USER."""
        self.stage = SignInStage.LISTING if self.wanted() else SignInStage.DONE
        self.started = time.time()
        self.offered = {}
        self.mechanism = ""
        if self.stage == SignInStage.LISTING:
            self.conn.send_raw("CAP LS 302")

    def finish(self) -> None:
        """Tell the server we are finished, so it can welcome us."""
        if self.stage != SignInStage.DONE:
            self.stage = SignInStage.DONE
            self.conn.send_raw("CAP END")

    def give_up(self, reason: str) -> None:
        """Carry on connecting without signing in, and say why."""
        self.conn.add_message(reason, speak=True)
        self.finish()

    def check_timeout(self) -> None:
        """Called now and then. If the server never finishes, carry on without it."""
        if self.stage != SignInStage.DONE and time.time() - self.started > LOGIN_TIMEOUT:
            self.conn.log("Sign in timed out in state " + self.stage)
            self.give_up("The server did not finish signing you in, so carrying on without it.")

    def on_cap(self, params: tuple[str, ...]) -> None:
        """The server answering our request to negotiate. params look like
        (your name, LS, the list) or (your name, ACK, sasl)."""
        sub = params[1].upper()
        if sub == "LS":
            listed = params[-1]
            more = len(params) > 3 and params[2] == "*"  # the list continues on the next line
            for item in listed.split():
                name, _, value = item.partition("=")
                self.offered[name.lower()] = value
            if more or self.stage != SignInStage.LISTING:
                return
            if "sasl" not in self.offered:
                self.give_up("This server does not offer signing in, so carrying on without it.")
                return
            choices = self.choices()
            if not choices:
                if self.conn.profile.certificate and not self.conn.profile.password:
                    self.give_up(
                        "This server does not accept signing in with a certificate, "
                        "so carrying on without it."
                    )
                else:
                    self.give_up(
                        "This server needs a kind of sign in that is not supported yet, "
                        "so carrying on without it."
                    )
                return
            self.mechanism = choices[0]
            self.stage = SignInStage.REQUESTED
            self.conn.send_raw("CAP REQ :sasl")
        elif sub == "ACK" and self.stage == SignInStage.REQUESTED:
            if "sasl" in params[-1].lower().split():
                self.stage = SignInStage.AUTHENTICATING
                self.conn.send_raw("AUTHENTICATE " + self.mechanism)
        elif sub == "NAK" and self.stage == SignInStage.REQUESTED:
            self.give_up("The server refused to let you sign in, so carrying on without it.")

    def on_authenticate(self, data: str) -> None:
        """The server asked for our details (it sends a plus sign)."""
        if self.stage != SignInStage.AUTHENTICATING or data != "+":
            return
        if self.mechanism == "EXTERNAL":
            # The certificate already says who you are, so there is nothing to send.
            self.conn.send_raw("AUTHENTICATE +")
            return
        name = self.login_name()
        secret = f"{name}\0{name}\0{self.conn.profile.password}"
        encoded = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        for start in range(0, len(encoded), CHUNK):
            self.conn.send_raw("AUTHENTICATE " + encoded[start : start + CHUNK])
        if len(encoded) % CHUNK == 0:
            self.conn.send_raw("AUTHENTICATE +")  # tells the server that was the last piece

    def on_result(self, command: str, params: tuple[str, ...]) -> None:
        """The server saying whether signing in worked (numbers 903 to 907)."""
        if self.stage != SignInStage.AUTHENTICATING:
            return
        if command == "903":
            if self.mechanism == "EXTERNAL":
                self.conn.add_message("Signed in with your certificate.", speak=True)
            else:
                self.conn.add_message("Signed in as " + self.login_name() + ".", speak=True)
            self.finish()
        elif command == "907":
            self.finish()  # already signed in
        elif command == "904" and self.mechanism == "EXTERNAL" and "PLAIN" in self.choices():
            # The certificate was not accepted, perhaps not yet added to your account.
            # Try the password instead.
            self.conn.add_message(
                "Your certificate was not accepted, so signing in with your password instead.", speak=True
            )
            self.mechanism = "PLAIN"
            self.conn.send_raw("AUTHENTICATE PLAIN")
        elif command in ("904", "905", "906"):
            reason = params[-1] if params else "the server refused"
            hint = ""
            if self.mechanism == "EXTERNAL":
                hint = " Your certificate may not be added to your account yet."
            self.give_up("Could not sign in: " + reason + "." + hint + " Carrying on without signing in.")

    def on_unknown_cap(self) -> None:
        """A server too old to know about signing in answers 421 for the CAP command."""
        if self.stage != SignInStage.DONE:
            self.conn.add_message(
                "This server does not support signing in, so carrying on without it.", speak=True
            )
            self.stage = SignInStage.DONE
