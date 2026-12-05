"""Shared pieces of the mIRC-style script engine: the error and control-flow
exceptions, the limits that keep scripts from running wild, and small helpers
for brackets, wildcards, numbers and sums."""

import ast
import math
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

# A statement from mirc_parser: ("cmd", text, line), ("if", branches, else_body, line)
# or ("while", condition, body, line).
Statement = tuple[Any, ...]
# What an event gives a script: nick, chan, target, text and so on.
Context = dict[str, str]


class TimerHandle(Protocol):
    """A timer the host set going, which can be stopped."""

    def Stop(self) -> Any: ...


class Host(Protocol):
    """What the engine needs from the rest of the program. script_host.ScriptHost
    is the real one; the tests use a fake one."""

    def echo(self, text: str) -> None: ...
    def report(self, text: str) -> None: ...
    def send_message(self, target: str, text: str) -> None: ...
    def send_action(self, target: str, text: str) -> None: ...
    def send_notice(self, target: str, text: str) -> None: ...
    def raw(self, line: str) -> None: ...
    def raw_line(self, line: str, script: str) -> None: ...
    def client_command(self, line: str) -> None: ...
    def speak(self, text: str) -> None: ...
    def play(self, name: str) -> None: ...
    def my_nick(self) -> str: ...
    def server_name(self) -> str: ...
    def network_name(self) -> str: ...
    def active_channel(self) -> str: ...
    def schedule(self, seconds: float, function: Callable[[], None]) -> TimerHandle: ...


class ScriptError(Exception):
    def __init__(self, message: str, line: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.line = line


class _Halt(Exception):
    pass


class _Return(Exception):
    def __init__(self, value: str = "") -> None:
        super().__init__()
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


MAX_STEPS = 20000  # most commands one event or alias may run before it is stopped


MAX_LOOP = 5000  # most times one while loop may go round


MAX_TIMERS = 20
MAX_CALC = 500  # longest sum $calc will work out
MAX_INTERVAL = 7 * 24 * 60 * 60  # longest wait between a timer's runs, in seconds (a week)


MAX_DEPTH = 20  # how deeply aliases may call each other


MAX_TEXT = 5000  # longest piece of text a script may build


_VAR = re.compile(r"%([A-Za-z_][A-Za-z0-9_.]*)")


def matching_paren(text: str, start: int) -> int:
    """Index of the ")" that closes the "(" at start, or -1."""
    depth = 0
    for k in range(start, len(text)):
        if text[k] == "(":
            depth += 1
        elif text[k] == ")":
            depth -= 1
            if depth == 0:
                return k
    return -1


def depth_map(text: str) -> list[int]:
    """For each character, how many ( ) pairs it is inside."""
    result = []
    depth = 0
    for ch in text:
        if ch == ")":
            depth = max(0, depth - 1)
        result.append(depth)
        if ch == "(":
            depth += 1
    return result


def split_top(text: str, separator: str) -> list[str]:
    """Split on a separator, but only where it is not inside brackets."""
    depth = depth_map(text)
    parts = []
    last = 0
    k = text.find(separator)
    while k >= 0:
        if depth[k] == 0:
            parts.append(text[last:k])
            last = k + len(separator)
            k = text.find(separator, last)
        else:
            k = text.find(separator, k + 1)
    parts.append(text[last:])
    return parts


def wild_match(pattern: str, text: str, case: bool = False) -> bool:
    """mIRC wildcards: * is anything, ? is one character.

    This walks along both strings once, going back only to the last *, so a
    pattern typed by someone in chat cannot make it take a long time."""
    pattern = re.sub(r"\*+", "*", pattern)[:200]
    if not case:
        pattern, text = pattern.lower(), text.lower()
    p = t = 0
    star = -1  # where the last * in the pattern was
    star_t = 0  # where in the text that * started matching
    while t < len(text):
        if p < len(pattern) and pattern[p] in ("?", text[t]) and pattern[p] != "*":
            p += 1
            t += 1
        elif p < len(pattern) and pattern[p] == "*":
            star, star_t = p, t
            p += 1
        elif star >= 0:
            # Let the last * take one more character, and try again from there.
            star_t += 1
            p, t = star + 1, star_t
        else:
            return False
    return pattern[p:].strip("*") == ""


def strip_flags(text: str) -> str:
    """Remove leading switches such as -a or -s from a command."""
    while True:
        match = re.match(r"-[A-Za-z][A-Za-z0-9]*(?:\s+|$)", text)
        if not match:
            return text
        text = text[match.end() :]


def to_number(text: str) -> int | float | None:
    """The number in text, or None if it is not one. A number too big to hold,
    such as 1e999, is not one either: it would break whatever used it."""
    text = text.strip()
    try:
        if "." in text or "e" in text.lower():
            number = float(text)
            return number if math.isfinite(number) else None
        return int(text)
    except ValueError:
        return None


def fmt_num(value: int | float) -> str:
    if isinstance(value, float):
        if not math.isfinite(value):  # not a number, or infinitely big
            raise ScriptError("that number is out of range")
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return format(value, ".10g")
    return str(value)


_CALC_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv,
    ast.Pow: operator.pow,
}


def safe_calc(expression: str) -> str:
    """Work out a sum like (2+3)*4 without running any code."""
    expression = expression.replace("^", "**").replace("\\", "//").strip()
    if len(expression) > MAX_CALC:
        raise ScriptError("that sum is too long")
    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError, MemoryError, ValueError):
        raise ScriptError("could not work out: " + expression) from None

    def walk(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = walk(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp) and type(node.op) in _CALC_OPS:
            left = walk(node.left)
            right = walk(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e12):
                raise ScriptError("that power is too big")
            try:
                result = _CALC_OPS[type(node.op)](left, right)
            except ZeroDivisionError:
                raise ScriptError("cannot divide by zero") from None
            if abs(result) > 1e300:
                raise ScriptError("that number is too big")
            return result
        raise ScriptError("could not work out: " + expression)

    try:
        result = walk(tree)
    except (RecursionError, OverflowError, ValueError, TypeError):
        raise ScriptError("could not work out: " + expression) from None
    if isinstance(result, complex):
        raise ScriptError("that sum has no ordinary answer: " + expression)
    return fmt_num(result)


class _Frame:
    def __init__(self, params: list[str], ctx: Context, script: str, literal: bool = False) -> None:
        self.params = params  # $1, $2 ...
        self.ctx = ctx  # $nick, $chan, $text ... for the event that started this
        self.script = script
        self.vars: dict[str, str] = {}  # local variables made with "var"
        # True for a timer's command, which was filled in already: nothing in it
        # is filled in again, so % and $ in it are just text.
        self.literal = literal


@dataclass(frozen=True)
class Deferred:
    """A $!identifier in a timer's command: worked out each time the timer fires.
    source is the identifier as written, without the !, such as "$time"."""

    source: str


# A command with most of it filled in: text, and Deferred pieces still to work out.
Pieces = list[str | Deferred]
