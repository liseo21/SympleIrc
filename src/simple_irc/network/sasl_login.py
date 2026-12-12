"""Signing in to a server (SASL).

Some servers and channels only let you in once you have signed in to your
account. This happens while connecting, before you join any channel, so the
channels you join already know who you are. It is only used for a server that
has a password or a certificate saved. Asking the server what it can do is
done by capabilities.py, which hands the list over here.

Two ways of signing in: with your certificate (EXTERNAL), which sends no
password at all, and with your login name and password (PLAIN). With a
certificate, that is tried first; if the server does not accept it and you
also have a password, the password is tried next.

Release 3.2 adds a third, SCRAM (scram.py), for a server with "Sign in without
sending my password" ticked: the password is proved, never sent. It comes
after the certificate and before PLAIN. If the server does not offer it, or
it does not work, PLAIN is used as before, and you are told."""

from __future__ import annotations

import base64
import binascii
import time
from enum import StrEnum
from typing import TYPE_CHECKING

from simple_irc.network.scram import MECHANISMS, ScramClient, ScramError

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection

LOGIN_TIMEOUT = 20  # seconds to wait for the server before carrying on without signing in
CHUNK = 400  # signing in sends the details in pieces of at most this many characters


class SignInStage(StrEnum):
    """How far signing in has got, on the current connection."""

    DONE = "done"  # finished, failed, or not wanted
    LISTING = "listing"  # waiting for the server's list of what it can do
    REQUESTED = "requested"  # asked to sign in
    AUTHENTICATING = "authenticating"  # sending the login name and password


class SignIn:
    """Signing in while connecting, for one server."""

    def __init__(self, conn: ServerConnection) -> None:
        self.conn = conn
        self.stage = SignInStage.DONE
        self.started = 0.0  # when the current attempt began
        self.offered: dict[str, str] = {}  # what the server said it can do
        self.mechanism = ""  # how we are signing in: "EXTERNAL", a SCRAM one, or "PLAIN"
        self.scram: ScramClient | None = None  # a SCRAM sign-in under way
        self.scram_step = 0  # 1 once our first message is sent, 2 once the proof is
        self.piece = ""  # an answer from the server that comes in pieces of CHUNK
        self.signed_in = False  # the server said signing in worked, so its services are real

    def wanted(self) -> bool:
        profile = self.conn.profile
        return bool(profile.password or profile.certificate)

    def choices(self) -> list[str]:
        """The ways to sign in that you have set up and the server accepts, best first.
        A server that does not list its ways is assumed to accept both."""
        listed = self.offered.get("sasl", "")
        accepted = listed.upper().split(",") if listed else ["EXTERNAL", "PLAIN"]
        profile = self.conn.profile
        mine = ["EXTERNAL"] if profile.certificate else []
        if profile.password:
            mine += [*MECHANISMS] if profile.scram else []
            mine.append("PLAIN")
        return [m for m in mine if m in accepted]

    def next_choice(self) -> str:
        """The way to try after the current one failed, or blank. Only one SCRAM
        is tried: if the best fails, the other would fail the same way."""
        choices = self.choices()
        later = choices[choices.index(self.mechanism) + 1 :] if self.mechanism in choices else []
        if self.mechanism in MECHANISMS:
            later = [m for m in later if m not in MECHANISMS]
        return later[0] if later else ""

    def send_encoded(self, text: str) -> None:
        """Send text in AUTHENTICATE pieces, as signing in does."""
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        for start in range(0, len(encoded), CHUNK):
            self.conn.send_raw("AUTHENTICATE " + encoded[start : start + CHUNK])
        if len(encoded) % CHUNK == 0:
            self.conn.send_raw("AUTHENTICATE +")  # tells the server that was the last piece

    def begin(self, mechanism: str) -> None:
        self.mechanism = mechanism
        self.scram = None
        self.scram_step = 0
        self.piece = ""
        self.conn.send_raw("AUTHENTICATE " + mechanism)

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
        self.scram = None
        self.scram_step = 0
        self.piece = ""
        self.signed_in = False

    def finish(self) -> None:
        """Finished, so the server can welcome us once the rest is done."""
        if self.stage != SignInStage.DONE:
            self.stage = SignInStage.DONE
            self.conn.caps.sign_in_finished()

    def give_up(self, reason: str) -> None:
        """Carry on connecting without signing in, and say why."""
        self.conn.add_message(reason, speak=True)
        self.finish()

    def check_timeout(self) -> None:
        """Called now and then. If the server never finishes, carry on without it."""
        if self.stage != SignInStage.DONE and time.time() - self.started > LOGIN_TIMEOUT:
            self.conn.log("Sign in timed out in state " + self.stage)
            self.give_up("The server did not finish signing you in, so carrying on without it.")

    def listed(self, offered: dict[str, str]) -> None:
        """The server's whole list of what it can do has arrived."""
        self.offered = dict(offered)
        if self.stage == SignInStage.LISTING:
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
            if self.conn.profile.scram and self.conn.profile.password and self.mechanism == "PLAIN":
                self.conn.add_message(
                    "This server does not offer signing in without sending your password (SCRAM), "
                    "so your password is sent the usual way, over the secure connection.",
                    speak=True,
                )
            self.stage = SignInStage.REQUESTED
            self.conn.caps.request(["sasl"])

    def acked(self, names: list[str]) -> None:
        """The server agreed to some of what was asked for."""
        if self.stage == SignInStage.REQUESTED and "sasl" in names:
            self.stage = SignInStage.AUTHENTICATING
            self.begin(self.mechanism)

    def refused(self, names: list[str]) -> None:
        """The server refused some of what was asked for."""
        if self.stage == SignInStage.REQUESTED and "sasl" in names:
            self.give_up("The server refused to let you sign in, so carrying on without it.")

    def on_authenticate(self, data: str) -> None:
        """The server asked for our details (it sends a plus sign), or, with
        SCRAM, sent its part."""
        if self.stage != SignInStage.AUTHENTICATING:
            return
        if self.mechanism in MECHANISMS:
            self.scram_answer(data)
            return
        if data != "+":
            return
        if self.mechanism == "EXTERNAL":
            # The certificate already says who you are, so there is nothing to send.
            self.conn.send_raw("AUTHENTICATE +")
            return
        name = self.login_name()
        self.send_encoded(f"{name}\0{name}\0{self.conn.profile.password}")

    def scram_answer(self, data: str) -> None:
        """One step of a SCRAM sign-in (scram.py)."""
        if self.scram_step == 0:
            if data != "+":
                return
            self.scram = ScramClient(self.mechanism, self.login_name(), self.conn.profile.password)
            self.scram_step = 1
            self.send_encoded(self.scram.first())
            return
        if len(self.piece) + len(data) > 4 * CHUNK:
            self.scram_failed("the server's answer was too long")
            return
        if len(data) == CHUNK:  # more to come
            self.piece += data
            return
        whole, self.piece = self.piece + ("" if data == "+" else data), ""
        try:
            text = base64.b64decode(whole, validate=True).decode("utf-8")
        except (binascii.Error, ValueError):
            self.scram_failed("the server's answer could not be read")
            return
        scram = self.scram
        if scram is None:
            return
        try:
            if self.scram_step == 1:
                answer = scram.final(text)
                self.scram_step = 2
                self.send_encoded(answer)
            elif self.scram_step == 2:
                scram.check(text)
                self.scram_step = 3
                self.conn.send_raw("AUTHENTICATE +")
        except ScramError as error:
            self.scram_failed(str(error))

    def scram_failed(self, reason: str) -> None:
        """Something the server said in a SCRAM sign-in cannot be right: stop,
        and do not send the password some other way on this connection."""
        self.conn.send_raw("AUTHENTICATE *")  # calls signing in off
        self.give_up(
            f"Stopped signing in: {reason}. Your password was not sent. Carrying on without signing in."
        )

    def on_result(self, command: str, params: tuple[str, ...]) -> None:
        """The server saying whether signing in worked (numbers 903 to 907)."""
        if self.stage != SignInStage.AUTHENTICATING:
            return
        if command == "903" and self.mechanism in MECHANISMS and self.scram_step != 3:
            # SCRAM: "signed in" only counts once the server has proved it knows your
            # password; a server that skips that step may not be the real one (release 9.1).
            self.give_up(
                "The server said you were signed in without proving it knows your password, "
                "so it was not believed. Carrying on without signing in."
            )
            return
        if command in ("903", "907"):
            self.signed_in = True
        if command == "903":
            if self.mechanism == "EXTERNAL":
                self.conn.add_message("Signed in with your certificate.", speak=True)
            elif self.mechanism in MECHANISMS:
                self.conn.add_message(
                    f"Signed in as {self.login_name()}, without sending your password.", speak=True
                )
            else:
                self.conn.add_message("Signed in as " + self.login_name() + ".", speak=True)
            self.finish()
        elif command == "907":
            self.finish()  # already signed in
        elif command == "904" and self.next_choice():
            # Not accepted: a certificate perhaps not yet added to your account, or an
            # account the server cannot check with SCRAM. Try the next way.
            following = self.next_choice()
            if self.mechanism == "EXTERNAL":
                said = "Your certificate was not accepted, so signing in with your password instead."
            else:
                said = (
                    "Signing in without sending your password did not work on this server, "
                    "so sending it the usual way, over the secure connection."
                )
            self.conn.add_message(said, speak=True)
            self.begin(following)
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
