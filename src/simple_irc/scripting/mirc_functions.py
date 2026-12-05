"""The $identifiers that take values in brackets, such as $len(), $left(),
$replace(), $calc() and $gettok(). Each one is a function called fn_NAME, listed in
FUNCTIONS at the end."""

import random
import re
from collections.abc import Callable

from simple_irc.protocol.irc_protocol import strip_codes
from simple_irc.scripting.mirc_common import MAX_TEXT, ScriptError, fmt_num, safe_calc, to_number


def _int(args: list[str], k: int, default: int = 0) -> int:
    if k >= len(args) or not args[k].strip():
        return default
    number = to_number(args[k])
    if number is None:
        raise ScriptError("expected a number, got: " + args[k])
    return int(number)


def _need(args: list[str], count: int, name: str) -> None:
    if len(args) < count:
        raise ScriptError(f"${name} needs {count} value(s)")


def fn_len(a: list[str]) -> str:
    _need(a, 1, "len")
    return str(len(a[0]))


def fn_left(a: list[str]) -> str:
    _need(a, 2, "left")
    return a[0][: _int(a, 1)]  # a negative number leaves that many off the end, as in mIRC


def fn_right(a: list[str]) -> str:
    _need(a, 2, "right")
    n = _int(a, 1)
    if n >= 0:
        return a[0][-n:] if n else ""
    return a[0][abs(n) :]


def fn_mid(a: list[str]) -> str:
    _need(a, 2, "mid")
    start = max(_int(a, 1, 1), 1) - 1
    if len(a) > 2 and a[2].strip():
        return a[0][start : start + max(_int(a, 2), 0)]
    return a[0][start:]


def fn_upper(a: list[str]) -> str:
    _need(a, 1, "upper")
    return a[0].upper()


def fn_lower(a: list[str]) -> str:
    _need(a, 1, "lower")
    return a[0].lower()


def fn_replace(a: list[str]) -> str:
    _need(a, 3, "replace")
    text = a[0]
    for k in range(1, len(a) - 1, 2):
        if a[k]:
            text = text.replace(a[k], a[k + 1])
    return text


def fn_remove(a: list[str]) -> str:
    _need(a, 2, "remove")
    text = a[0]
    for piece in a[1:]:
        if piece:
            text = text.replace(piece, "")
    return text


def fn_pos(a: list[str]) -> str:
    _need(a, 2, "pos")
    nth = max(_int(a, 2, 1), 1)
    found = -1
    for _ in range(nth):
        found = a[0].find(a[1], found + 1)
        if found < 0:
            return ""
    return str(found + 1)


def fn_str(a: list[str]) -> str:
    _need(a, 2, "str")
    count = max(_int(a, 1), 0)
    count = min(count, MAX_TEXT // max(len(a[0]), 1) + 1)  # never build more than is kept
    return (a[0] * count)[:MAX_TEXT]


def fn_rand(a: list[str]) -> str:
    _need(a, 1, "rand")
    n = _int(a, 0)
    return str(random.randrange(n)) if n > 0 else "0"


def fn_r(a: list[str]) -> str:
    _need(a, 2, "r")
    low, high = _int(a, 0), _int(a, 1)
    if low > high:
        low, high = high, low
    return str(random.randint(low, high))


def fn_calc(a: list[str]) -> str:
    _need(a, 1, "calc")
    return safe_calc(a[0])


def fn_abs(a: list[str]) -> str:
    _need(a, 1, "abs")
    number = to_number(a[0])
    if number is None:
        raise ScriptError("$abs needs a number")
    return fmt_num(abs(number))


def fn_int(a: list[str]) -> str:
    _need(a, 1, "int")
    number = to_number(a[0])
    if number is None:
        raise ScriptError("$int needs a number")
    return str(int(number))


def fn_round(a: list[str]) -> str:
    _need(a, 1, "round")
    number = to_number(a[0])
    if number is None:
        raise ScriptError("$round needs a number")
    return fmt_num(round(number, _int(a, 1, 0)))


def fn_sqrt(a: list[str]) -> str:
    _need(a, 1, "sqrt")
    number = to_number(a[0])
    if number is None or number < 0:
        raise ScriptError("$sqrt needs a number that is not negative")
    return fmt_num(number**0.5)


def fn_chr(a: list[str]) -> str:
    _need(a, 1, "chr")
    code = _int(a, 0)
    if not 0 < code < 0x110000:
        raise ScriptError("$chr needs a number from 1 up")
    if 0xD800 <= code <= 0xDFFF:
        raise ScriptError(f"$chr({code}) is not a character: 55296 to 57343 are only halves of one")
    return chr(code)


def fn_asc(a: list[str]) -> str:
    _need(a, 1, "asc")
    return str(ord(a[0][0])) if a[0] else "0"


def fn_strip(a: list[str]) -> str:
    _need(a, 1, "strip")
    return strip_codes(a[0])


def _tokens(text: str, code: int) -> tuple[list[str], str]:
    delimiter = chr(code) if 0 < code < 0x110000 else " "
    return [t for t in text.split(delimiter) if t != ""], delimiter


def fn_gettok(a: list[str]) -> str:
    _need(a, 3, "gettok")
    tokens, delimiter = _tokens(a[0], _int(a, 2, 32))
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


def fn_numtok(a: list[str]) -> str:
    _need(a, 2, "numtok")
    return str(len(_tokens(a[0], _int(a, 1, 32))[0]))


def fn_istok(a: list[str]) -> str:
    _need(a, 3, "istok")
    tokens, _ = _tokens(a[0], _int(a, 2, 32))
    return "1" if a[1].lower() in [t.lower() for t in tokens] else "0"


# Every $function(...) a script can use, by name.
FUNCTIONS: dict[str, Callable[[list[str]], str]] = {
    "len": fn_len,
    "left": fn_left,
    "right": fn_right,
    "mid": fn_mid,
    "upper": fn_upper,
    "lower": fn_lower,
    "replace": fn_replace,
    "remove": fn_remove,
    "pos": fn_pos,
    "str": fn_str,
    "rand": fn_rand,
    "r": fn_r,
    "calc": fn_calc,
    "abs": fn_abs,
    "int": fn_int,
    "round": fn_round,
    "sqrt": fn_sqrt,
    "chr": fn_chr,
    "asc": fn_asc,
    "strip": fn_strip,
    "gettok": fn_gettok,
    "numtok": fn_numtok,
    "istok": fn_istok,
}
