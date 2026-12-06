"""The spell checker built into Windows 8 and later (ISpellCheckerFactory), reached
through ctypes, so no dictionary is shipped and nothing new is installed. It
uses your Windows language. Nothing is ever added to Windows' own word list:
your own words are kept by spelling.py.

Only what release 1.10 needs: check a text for misspelt words, and suggest
spellings for one. Both are empty where Windows has no spell checker."""

from __future__ import annotations

import contextlib
import ctypes
import locale
from ctypes import POINTER, byref, c_int, c_uint32, c_void_p, c_wchar_p
from dataclasses import dataclass
from typing import Any

S_OK = 0
CLSCTX_INPROC_SERVER = 1
COINIT_APARTMENTTHREADED = 2
MAX_SUGGESTIONS = 10


class GUID(ctypes.Structure):
    _fields_ = [
        ("data1", c_uint32),
        ("data2", ctypes.c_uint16),
        ("data3", ctypes.c_uint16),
        ("data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def parse(cls, text: str) -> GUID:
        hexed = text.strip("{}").replace("-", "")
        raw = bytes.fromhex(hexed)
        return cls(
            int.from_bytes(raw[0:4], "big"),
            int.from_bytes(raw[4:6], "big"),
            int.from_bytes(raw[6:8], "big"),
            (ctypes.c_ubyte * 8)(*raw[8:]),
        )


CLSID_FACTORY = GUID.parse("7AB36653-1796-484B-BDFA-E74F1DB7C1DC")
IID_FACTORY = GUID.parse("8E018A9D-2415-4677-BF08-794EA61F94BB")


def method(pointer: c_void_p, index: int, *argtypes: Any):  # noqa: ANN201
    """Method number index of a COM object, ready to call with its arguments."""
    vtable = ctypes.cast(pointer, POINTER(POINTER(c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(c_int, c_void_p, *argtypes)  # pyright: ignore[reportAttributeAccessIssue]
    function = prototype(vtable[index])
    return lambda *args: function(pointer, *args)


def release(pointer: c_void_p) -> None:
    if pointer:
        method(pointer, 2)()


@dataclass(frozen=True)
class Misspelt:
    start: int  # where in the text, counted in characters
    length: int

    def word(self, text: str) -> str:
        return text[self.start : self.start + self.length]


class WindowsSpelling:
    """One spell checker, for your Windows language. Use it on the window's thread."""

    def __init__(self) -> None:
        self.checker = c_void_p()
        self.language = ""
        self.problem = ""
        try:
            self.start()
        except (AttributeError, OSError) as error:
            self.problem = str(error) or "Windows has no spell checker"
            self.checker = c_void_p()

    def start(self) -> None:
        ole32 = ctypes.windll.ole32  # pyright: ignore[reportAttributeAccessIssue]
        ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)  # already done by wx: harmless
        factory = c_void_p()
        result = ole32.CoCreateInstance(
            byref(CLSID_FACTORY), None, CLSCTX_INPROC_SERVER, byref(IID_FACTORY), byref(factory)
        )
        if result != S_OK or not factory:
            raise OSError("Windows has no spell checker")
        try:
            for language in self.languages():
                supported = c_int()
                if (
                    method(factory, 4, c_wchar_p, POINTER(c_int))(language, byref(supported)) == S_OK
                    and supported
                ):
                    checker = c_void_p()
                    if method(factory, 5, c_wchar_p, POINTER(c_void_p))(language, byref(checker)) == S_OK:
                        self.checker, self.language = checker, language
                        return
            raise OSError("Windows has no spell checker for your language")
        finally:
            release(factory)

    @staticmethod
    def languages() -> list[str]:
        """Your Windows language first, then plain English as a fallback."""
        found: list[str] = []
        with contextlib.suppress(AttributeError, OSError):
            buffer = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, 85):  # pyright: ignore[reportAttributeAccessIssue]
                found.append(buffer.value)
        with contextlib.suppress(ValueError):
            code = locale.getlocale()[0]
            if code:
                found.append(code.replace("_", "-"))
        return [*dict.fromkeys([*found, "en-US"])]

    @property
    def ready(self) -> bool:
        return bool(self.checker)

    def check(self, text: str) -> list[Misspelt]:
        """Where the misspelt words are in text."""
        if not self.checker or not text:
            return []
        errors = c_void_p()
        if method(self.checker, 4, c_wchar_p, POINTER(c_void_p))(text, byref(errors)) != S_OK or not errors:
            return []
        found: list[Misspelt] = []
        try:
            while len(found) < 1000:
                error = c_void_p()
                if method(errors, 3, POINTER(c_void_p))(byref(error)) != S_OK or not error:
                    break  # S_FALSE: no more
                try:
                    start, length = c_uint32(), c_uint32()
                    method(error, 3, POINTER(c_uint32))(byref(start))
                    method(error, 4, POINTER(c_uint32))(byref(length))
                    found.append(Misspelt(start.value, length.value))
                finally:
                    release(error)
        finally:
            release(errors)
        return found

    def suggest(self, word: str) -> list[str]:
        """Spellings Windows suggests for word, best first."""
        if not self.checker or not word:
            return []
        strings = c_void_p()
        if method(self.checker, 5, c_wchar_p, POINTER(c_void_p))(word, byref(strings)) != S_OK or not strings:
            return []
        free = ctypes.windll.ole32.CoTaskMemFree  # pyright: ignore[reportAttributeAccessIssue]
        found: list[str] = []
        try:
            while len(found) < MAX_SUGGESTIONS:
                item, fetched = c_void_p(), c_uint32()
                if (
                    method(strings, 3, c_uint32, POINTER(c_void_p), POINTER(c_uint32))(
                        1, byref(item), byref(fetched)
                    )
                    != S_OK
                ):
                    break
                if not fetched.value or not item:
                    break
                found.append(ctypes.wstring_at(item.value or 0))
                free(item)
        finally:
            release(strings)
        return found

    def close(self) -> None:
        release(self.checker)
        self.checker = c_void_p()
