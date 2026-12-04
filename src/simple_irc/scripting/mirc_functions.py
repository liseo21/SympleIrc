"""The $identifiers that take values in brackets, such as $len(), $left(),
$replace(), $calc() and $gettok(). Each one is a method called fn_NAME."""

import random
import re

from simple_irc.scripting.mirc_common import MAX_TEXT, ScriptError, fmt_num, safe_calc, to_number

_CODES = re.compile(r"\x03\d{1,2}(?:,\d{1,2})?|[\x02\x0f\x16\x1d\x1f]")


class MircFunctionsMixin:
    """The $function(...) identifiers."""

    @staticmethod
    def _int(args: list[str], k: int, default: int = 0) -> int:
        if k >= len(args) or not args[k].strip():
            return default
        number = to_number(args[k])
        if number is None:
            raise ScriptError("expected a number, got: " + args[k])
        return int(number)

    @staticmethod
    def _need(args: list[str], count: int, name: str) -> None:
        if len(args) < count:
            raise ScriptError(f"${name} needs {count} value(s)")

    def fn_len(self, a: list[str]) -> str:
        self._need(a, 1, "len")
        return str(len(a[0]))

    def fn_left(self, a: list[str]) -> str:
        self._need(a, 2, "left")
        n = self._int(a, 1)
        return a[0][:n] if n >= 0 else a[0][:n]

    def fn_right(self, a: list[str]) -> str:
        self._need(a, 2, "right")
        n = self._int(a, 1)
        if n >= 0:
            return a[0][-n:] if n else ""
        return a[0][abs(n) :]

    def fn_mid(self, a: list[str]) -> str:
        self._need(a, 2, "mid")
        start = max(self._int(a, 1, 1), 1) - 1
        if len(a) > 2 and a[2].strip():
            return a[0][start : start + max(self._int(a, 2), 0)]
        return a[0][start:]

    def fn_upper(self, a: list[str]) -> str:
        self._need(a, 1, "upper")
        return a[0].upper()

    def fn_lower(self, a: list[str]) -> str:
        self._need(a, 1, "lower")
        return a[0].lower()

    def fn_replace(self, a: list[str]) -> str:
        self._need(a, 3, "replace")
        text = a[0]
        for k in range(1, len(a) - 1, 2):
            if a[k]:
                text = text.replace(a[k], a[k + 1])
        return text

    def fn_remove(self, a: list[str]) -> str:
        self._need(a, 2, "remove")
        text = a[0]
        for piece in a[1:]:
            if piece:
                text = text.replace(piece, "")
        return text

    def fn_pos(self, a: list[str]) -> str:
        self._need(a, 2, "pos")
        nth = max(self._int(a, 2, 1), 1)
        found = -1
        for _ in range(nth):
            found = a[0].find(a[1], found + 1)
            if found < 0:
                return ""
        return str(found + 1)

    def fn_str(self, a: list[str]) -> str:
        self._need(a, 2, "str")
        count = max(self._int(a, 1), 0)
        return (a[0] * count)[:MAX_TEXT]

    def fn_rand(self, a: list[str]) -> str:
        self._need(a, 1, "rand")
        n = self._int(a, 0)
        return str(random.randrange(n)) if n > 0 else "0"

    def fn_r(self, a: list[str]) -> str:
        self._need(a, 2, "r")
        low, high = self._int(a, 0), self._int(a, 1)
        if low > high:
            low, high = high, low
        return str(random.randint(low, high))

    def fn_calc(self, a: list[str]) -> str:
        self._need(a, 1, "calc")
        return safe_calc(a[0])

    def fn_abs(self, a: list[str]) -> str:
        self._need(a, 1, "abs")
        number = to_number(a[0])
        if number is None:
            raise ScriptError("$abs needs a number")
        return fmt_num(abs(number))

    def fn_int(self, a: list[str]) -> str:
        self._need(a, 1, "int")
        number = to_number(a[0])
        if number is None:
            raise ScriptError("$int needs a number")
        return str(int(number))

    def fn_round(self, a: list[str]) -> str:
        self._need(a, 1, "round")
        number = to_number(a[0])
        if number is None:
            raise ScriptError("$round needs a number")
        return fmt_num(round(number, self._int(a, 1, 0)))

    def fn_sqrt(self, a: list[str]) -> str:
        self._need(a, 1, "sqrt")
        number = to_number(a[0])
        if number is None or number < 0:
            raise ScriptError("$sqrt needs a number that is not negative")
        return fmt_num(number**0.5)

    def fn_chr(self, a: list[str]) -> str:
        self._need(a, 1, "chr")
        code = self._int(a, 0)
        if not 0 < code < 0x110000:
            raise ScriptError("$chr needs a number from 1 up")
        return chr(code)

    def fn_asc(self, a: list[str]) -> str:
        self._need(a, 1, "asc")
        return str(ord(a[0][0])) if a[0] else "0"

    def fn_strip(self, a: list[str]) -> str:
        self._need(a, 1, "strip")
        return _CODES.sub("", a[0])

    def _tokens(self, text: str, code: int) -> tuple[list[str], str]:
        delimiter = chr(code) if 0 < code < 0x110000 else " "
        return [t for t in text.split(delimiter) if t != ""], delimiter

    def fn_gettok(self, a: list[str]) -> str:
        self._need(a, 3, "gettok")
        tokens, delimiter = self._tokens(a[0], self._int(a, 2, 32))
        which = a[1].strip()
        match = re.fullmatch(r"(-?\d+)(-(\d*))?", which)
        if not match:
            raise ScriptError("$gettok needs a position like 2, -1 or 2-")
        first = int(match.group(1))
        if match.group(2) is None:
            if first == 0 or abs(first) > len(tokens):
                return ""
            return tokens[first - 1] if first > 0 else tokens[first]
        last = int(match.group(3)) if match.group(3) else len(tokens)
        return delimiter.join(tokens[max(first, 1) - 1 : last])

    def fn_numtok(self, a: list[str]) -> str:
        self._need(a, 2, "numtok")
        return str(len(self._tokens(a[0], self._int(a, 1, 32))[0]))

    def fn_istok(self, a: list[str]) -> str:
        self._need(a, 3, "istok")
        tokens, _ = self._tokens(a[0], self._int(a, 2, 32))
        return "1" if a[1].lower() in [t.lower() for t in tokens] else "0"
