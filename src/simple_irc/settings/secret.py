"""Locking saved passwords, so they are not plain text in settings.json.

Windows does the locking (its Data Protection API), tied to your Windows
account: only you, signed in to Windows on this computer, can unlock them.
Someone who copies settings.json to another computer, or opens it as another
Windows user, gets nothing they can read. There is no extra password to
remember. A program running as you could still unlock them, as with any
password a program keeps for you."""

import base64
import binascii
import ctypes
import logging
import sys

logger = logging.getLogger(__name__)

WINDOWS_PREFIX = "dpapi:"
MAC_PREFIX = "keychain:"
PREFIX = MAC_PREFIX if sys.platform == "darwin" else WINDOWS_PREFIX
_ENTROPY = b"SimpleIRC server password"  # so other programs' locked data is not mixed up with ours
_UI_FORBIDDEN = 0x1  # never pop up a window asking about it


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> tuple[_Blob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _crypt(name: str, data: bytes) -> bytes | None:
    """Run CryptProtectData or CryptUnprotectData. None if it did not work."""
    if sys.platform != "win32":
        return None
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    function = getattr(crypt32, name)
    function.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_wchar_p,
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_Blob),
    ]
    function.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    given, _keep = _blob(data)
    entropy, _keep_entropy = _blob(_ENTROPY)
    out = _Blob()
    if not function(
        ctypes.byref(given), None, ctypes.byref(entropy), None, None, _UI_FORBIDDEN, ctypes.byref(out)
    ):
        return None
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(ctypes.cast(out.data, ctypes.c_void_p))


def mac_cipher(create: bool):
    """Use one Keychain-backed encryption key for this user's settings."""
    import fcntl

    from cryptography.fernet import Fernet
    from keyring.backends.macOS import Keyring

    from simple_irc.settings.paths import data_folder

    folder = data_folder()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / ".keychain-lock").open("a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        keychain = Keyring()
        service, account = "org.simpleirc.client", "settings-encryption"
        key = keychain.get_password(service, account)
        if key is None and create:
            key = Fernet.generate_key().decode("ascii")
            keychain.set_password(service, account, key)
        return Fernet(key.encode("ascii")) if key else None


def lock(password: str) -> str | None:
    """Lock a password for saving. None if Windows could not lock it."""
    if sys.platform == "darwin":
        try:
            cipher = mac_cipher(create=True)
            if cipher is not None:
                return MAC_PREFIX + cipher.encrypt(password.encode("utf-8")).decode("ascii")
        except Exception:
            logger.warning("The macOS Keychain could not protect a saved setting.")
        return None
    locked = _crypt("CryptProtectData", password.encode("utf-8"))
    if locked is None:
        logger.warning("A password could not be locked, so it is saved as it is.")
        return None
    return PREFIX + base64.b64encode(locked).decode("ascii")


def unlock(saved: str) -> str | None:
    """Unlock a saved password. None if it cannot be: it was locked by another
    Windows account or on another computer, or the file was damaged."""
    if saved.startswith(MAC_PREFIX) and sys.platform == "darwin":
        try:
            cipher = mac_cipher(create=False)
            if cipher is not None:
                return cipher.decrypt(saved[len(MAC_PREFIX) :].encode("ascii")).decode("utf-8")
        except Exception:
            logger.warning("A Keychain-protected setting could not be unlocked.")
        return None
    if not saved.startswith(WINDOWS_PREFIX):
        return None
    try:
        data = base64.b64decode(saved[len(WINDOWS_PREFIX) :], validate=True)
    except (binascii.Error, ValueError):
        return None
    plain = _crypt("CryptUnprotectData", data)
    if plain is None:
        return None
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        return None
