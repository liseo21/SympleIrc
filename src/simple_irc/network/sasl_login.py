"""Signing in to a server (SASL PLAIN).

Some servers and channels only let you in once you have signed in to your
account. This happens while connecting, before you join any channel, so the
channels you join already know who you are. It is only used for a server that
has a password saved. Without a password, connecting works exactly as before."""

import base64
import time
from enum import StrEnum

LOGIN_TIMEOUT = 20  # seconds to wait for the server before carrying on without signing in
CHUNK = 400  # signing in sends the details in pieces of at most this many characters


class SignIn(StrEnum):
    """How far signing in has got, on the current connection."""

    DONE = "done"  # finished, failed, or not wanted
    LISTING = "listing"  # asked the server what it can do
    REQUESTED = "requested"  # asked to sign in
    AUTHENTICATING = "authenticating"  # sending the login name and password


class SaslMixin:
    """Signing in while connecting."""

    def wants_login(self) -> bool:
        return bool(self.profile.password)

    def login_name(self) -> str:
        """The name to sign in with. Not self.nick, which may have changed to
        something like Apple_ if the nickname was taken."""
        return self.profile.account or self.profile.nick

    def start_login(self) -> None:
        """Called as soon as the connection opens, before NICK and USER."""
        self.cap_state = SignIn.LISTING if self.wants_login() else SignIn.DONE
        self.cap_started = time.time()
        self.cap_offered = {}
        if self.cap_state == SignIn.LISTING:
            self.send_raw("CAP LS 302")

    def end_login(self) -> None:
        """Tell the server we are finished, so it can welcome us."""
        if self.cap_state != SignIn.DONE:
            self.cap_state = SignIn.DONE
            self.send_raw("CAP END")

    def check_login_timeout(self) -> None:
        """Called now and then. If the server never finishes, carry on without it."""
        waiting = self.cap_state in (SignIn.LISTING, SignIn.REQUESTED, SignIn.AUTHENTICATING)
        if waiting and time.time() - self.cap_started > LOGIN_TIMEOUT:
            self.add_message(
                "The server did not finish signing you in, so carrying on without it.",
                speak=True,
            )
            self.log("Sign in timed out in state " + self.cap_state)
            self.end_login()

    def handle_cap(self, params: list[str]) -> None:
        """The server answering our request to negotiate. params look like
        [your name, LS, the list] or [your name, ACK, sasl]."""
        sub = params[1].upper()
        if sub == "LS":
            more = len(params) > 3 and params[2] == "*"  # the list continues on the next line
            for item in params[-1].split():
                name, _, value = item.partition("=")
                self.cap_offered[name.lower()] = value
            if more or self.cap_state != SignIn.LISTING:
                return
            if "sasl" not in self.cap_offered:
                self.add_message(
                    "This server does not offer signing in, so carrying on without it.", speak=True
                )
                self.end_login()
                return
            mechanisms = self.cap_offered["sasl"]
            if mechanisms and "PLAIN" not in mechanisms.upper().split(","):
                self.add_message(
                    "This server needs a kind of sign in that is not supported yet, "
                    "so carrying on without it.",
                    speak=True,
                )
                self.end_login()
                return
            self.cap_state = SignIn.REQUESTED
            self.send_raw("CAP REQ :sasl")
        elif sub == "ACK" and self.cap_state == SignIn.REQUESTED:
            if "sasl" in params[-1].lower().split():
                self.cap_state = SignIn.AUTHENTICATING
                self.send_raw("AUTHENTICATE PLAIN")
        elif sub == "NAK" and self.cap_state == SignIn.REQUESTED:
            self.add_message("The server refused to let you sign in, so carrying on without it.", speak=True)
            self.end_login()

    def handle_authenticate(self, data: str) -> None:
        """The server asked for our details (it sends a plus sign)."""
        if self.cap_state != SignIn.AUTHENTICATING or data != "+":
            return
        name = self.login_name()
        password = self.profile.password
        secret = f"{name}\0{name}\0{password}"
        encoded = base64.b64encode(secret.encode("utf-8")).decode("ascii")
        for start in range(0, len(encoded), CHUNK):
            self.send_raw("AUTHENTICATE " + encoded[start : start + CHUNK])
        if len(encoded) % CHUNK == 0:
            self.send_raw("AUTHENTICATE +")  # tells the server that was the last piece

    def handle_login_result(self, command: str, params: list[str]) -> None:
        """The server saying whether signing in worked (numbers 900 to 907)."""
        if self.cap_state != SignIn.AUTHENTICATING:
            return
        if command == "903":
            self.add_message("Signed in as " + self.login_name() + ".", speak=True)
            self.end_login()
        elif command == "907":
            self.end_login()  # already signed in
        elif command in ("904", "905", "906"):
            reason = params[-1] if params else "the server refused"
            self.add_message("Could not sign in: " + reason + ". Carrying on without signing in.", speak=True)
            self.end_login()

    def handle_unknown_cap(self, params: list[str]) -> None:
        """A server too old to know about signing in answers 421 for the CAP command."""
        if self.cap_state != SignIn.DONE:
            self.add_message(
                "This server does not support signing in, so carrying on without it.", speak=True
            )
            self.cap_state = SignIn.DONE
