"""Your own certificate, for signing in without a password (SASL EXTERNAL,
often called CertFP).

It is one file in PEM form holding your certificate and its private key, made
with a tool such as OpenSSL. The server sees it when the secure connection
opens, and once you have told your account about it (on Libera.Chat: connect
with it while signed in with your password, then /msg NickServ CERT ADD), it
signs you in by itself. Only the file's location is saved in your settings."""

from __future__ import annotations

import hashlib
import re
import ssl
from pathlib import Path

_PEM_CERTIFICATE = re.compile(r"-----BEGIN CERTIFICATE-----\s+.*?-----END CERTIFICATE-----", re.DOTALL)


class CertificateFileError(Exception):
    """Your certificate file could not be used. The message says why, in plain words."""


def load_into(context: ssl.SSLContext, path: str) -> None:
    """Give the secure connection your certificate. Raises CertificateFileError."""
    try:
        context.load_cert_chain(path, password=_no_password)
    except FileNotFoundError:
        raise CertificateFileError(f"the certificate file {path} was not found") from None
    except (ssl.SSLError, ValueError, OSError) as error:
        raise CertificateFileError(f"the certificate file {path} could not be used: {why(error)}") from None


def _no_password() -> str:
    """A private key locked with a password cannot be used: there is no way to ask
    for its password while connecting, so this makes loading it fail at once."""
    raise ValueError("its private key is locked with a password")


def why(error: BaseException) -> str:
    if isinstance(error, ValueError) and "password" in str(error):
        return "its private key is locked with a password. Use a key without one"
    if isinstance(error, ssl.SSLError):
        return "it must hold both your certificate and its private key, in PEM form"
    return str(error) or type(error).__name__


def check(path: str) -> str | None:
    """Whether path is a certificate file that can be used: None if so, or why not."""
    try:
        load_into(ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT), path)
    except CertificateFileError as error:
        message = str(error)
        return message[0].upper() + message[1:] + "."
    return None


def fingerprints(path: str) -> dict[str, str]:
    """The certificate's fingerprints, which some networks ask you to register:
    {"SHA-512": "ab12...", "SHA-256": ..., "SHA-1": ...}. Empty if it cannot be read."""
    try:
        text = Path(path).read_text(encoding="ascii", errors="replace")
    except OSError:
        return {}
    found = _PEM_CERTIFICATE.search(text)
    if not found:
        return {}
    try:
        der = ssl.PEM_cert_to_DER_cert(found.group(0))
    except ValueError:
        return {}
    return {
        "SHA-512": hashlib.sha512(der).hexdigest(),
        "SHA-256": hashlib.sha256(der).hexdigest(),
        "SHA-1": hashlib.sha1(der).hexdigest(),
    }
