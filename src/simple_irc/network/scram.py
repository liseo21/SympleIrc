"""Signing in without sending your password (SCRAM, release 3.2).

With SCRAM, the program proves to the server that it knows your password, and
the server proves the same back, but the password itself is never sent, not
even over the secure connection. If the server cannot prove it knows your
password, the program stops signing in: something is pretending to be it.

This follows RFC 5802 (SCRAM) and RFC 7677 (SCRAM-SHA-256), with SHA-512 as
well. Everything here is Python's own hashlib, hmac and secrets."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

MECHANISMS = {"SCRAM-SHA-512": "sha512", "SCRAM-SHA-256": "sha256"}  # best first
# How many rounds of hashing the server may ask for. Fewer is too weak to be
# worth it; more would make a hostile server freeze the program while it works.
MIN_ROUNDS = 4096
MAX_ROUNDS = 600_000


class ScramError(Exception):
    """Something the server said cannot be right. Its text is in plain words."""


def escape_name(name: str) -> str:
    """A login name as SCRAM writes it: = and , are written =3D and =2C."""
    return name.replace("=", "=3D").replace(",", "=2C")


def parse(message: str) -> dict[str, str]:
    """r=abc,s=xyz,i=4096 as {"r": "abc", "s": "xyz", "i": "4096"}."""
    parts: dict[str, str] = {}
    for item in message.split(","):
        if len(item) >= 2 and item[1] == "=":
            parts.setdefault(item[0], item[2:])
    return parts


class ScramClient:
    """One SCRAM sign-in: first(), then final(server_first), then check(server_final)."""

    def __init__(self, mechanism: str, name: str, password: str, nonce: str = "") -> None:
        self.hash = MECHANISMS[mechanism]
        self.password = password.encode("utf-8")
        self.nonce = nonce or secrets.token_urlsafe(24)  # tests give their own
        self.first_bare = f"n={escape_name(name)},r={self.nonce}"
        self.server_signature = b""

    def hmac(self, key: bytes, text: bytes) -> bytes:
        return hmac.new(key, text, self.hash).digest()

    def first(self) -> str:
        """The first message: who you are, and a random number."""
        return "n,," + self.first_bare

    def final(self, server_first: str) -> str:
        """The proof that you know the password, worked out from the server's answer."""
        parts = parse(server_first)
        nonce, salt_text, rounds_text = parts.get("r", ""), parts.get("s", ""), parts.get("i", "")
        if "m" in parts or not nonce.startswith(self.nonce) or len(nonce) == len(self.nonce):
            raise ScramError("the server's answer did not match what was sent")
        try:
            salt = base64.b64decode(salt_text, validate=True)
            rounds = int(rounds_text)
        except ValueError:
            raise ScramError("the server's answer could not be read") from None
        if not salt:
            raise ScramError("the server's answer could not be read")
        if not MIN_ROUNDS <= rounds <= MAX_ROUNDS:
            raise ScramError(f"the server asked for {rounds} rounds, which is not safe")
        salted = hashlib.pbkdf2_hmac(self.hash, self.password, salt, rounds)
        client_key = self.hmac(salted, b"Client Key")
        stored_key = hashlib.new(self.hash, client_key).digest()
        without_proof = f"c=biws,r={nonce}"
        said = f"{self.first_bare},{server_first},{without_proof}".encode()
        signature = self.hmac(stored_key, said)
        proof = bytes(a ^ b for a, b in zip(client_key, signature, strict=True))
        self.server_signature = self.hmac(self.hmac(salted, b"Server Key"), said)
        return f"{without_proof},p={base64.b64encode(proof).decode('ascii')}"

    def check(self, server_final: str) -> None:
        """Whether the server proved it knows your password. Raises ScramError if not."""
        parts = parse(server_final)
        if "e" in parts:
            raise ScramError(f"the server said {parts['e']}")
        try:
            given = base64.b64decode(parts.get("v", ""), validate=True)
        except ValueError:
            given = b""
        if not self.server_signature or not hmac.compare_digest(given, self.server_signature):
            raise ScramError("the server could not prove it knows your password")
