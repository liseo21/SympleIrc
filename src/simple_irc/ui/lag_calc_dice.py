"""Is the server slow (/lag, release 3.57), a quick calculator (/calc, release
3.58), and dice and picking at random (/roll and /pick, release 3.59).

  /lag             asks the server for an answer and says how long it took,
                   and how long you have been connected
  /calc 12*7+3     says the answer; x, ^ and the like work too.
                   /calc send 12*7 puts "12*7 = 84" in the typing box
  /roll 2d6        rolls two six-sided dice and says what came up; /roll on
                   its own rolls one. /roll send 2d6 sends it to the channel
  /pick a, b, c    picks one at random; "or" works as well as commas.
                   /pick send a, b sends it to the channel

Nothing is sent to anyone unless you say send (/lag only asks the server)."""

from __future__ import annotations

import ast
import operator
import random
import re
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

LAG_TOKEN = "simpleirc-lag-"
MAX_SUM = 200  # characters in a sum
MAX_POWER = 100
MAX_DICE = 20
MAX_SIDES = 1000
MAX_CHOICES = 50
DICE = re.compile(r"^(\d*)d(\d+)([+-]\d+)?$")
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}


def sending(argument: str) -> tuple[bool, str]:
    """(whether it starts with "send", the rest)."""
    words = argument.strip()
    if words.lower() == "send" or words.lower().startswith("send "):
        return True, words[4:].strip()
    return False, words


# ---- /lag (release 3.57) -----------------------------------------------------------


def lag(frame: MainFrame) -> None:
    say = frame.review.speak_now
    conn = frame.servers.active
    if conn is None or not conn.registered:
        say("Connect to a server first.")
        return
    token = f"{LAG_TOKEN}{time.monotonic_ns()}"
    conn.lag_asked = (token, time.monotonic())
    conn.send_raw(f"PING :{token}")
    say("Asking the server...")


# ---- /calc (release 3.58) ----------------------------------------------------------


def work_out(text: str) -> float | int:
    """The answer to a sum, or ValueError / ZeroDivisionError."""
    if not text or len(text) > MAX_SUM:
        raise ValueError
    text = text.replace("×", "*").replace("÷", "/").replace("^", "**")
    text = re.sub(r"(?<=[\d)\s])[xX](?=[\d(\s])", "*", text)
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as error:
        raise ValueError from error

    def value(node: ast.AST) -> float | int:
        if isinstance(node, ast.Expression):
            return value(node.body)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int | float)
            and not isinstance(node.value, bool)
        ):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            inner = value(node.operand)
            return -inner if isinstance(node.op, ast.USub) else inner
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > MAX_POWER or abs(left) > 10**6):
                raise ValueError
            return OPERATORS[type(node.op)](left, right)
        raise ValueError

    answer = value(tree)
    if isinstance(answer, complex) or abs(answer) > 1e100:
        raise ValueError
    return answer


def shown(number: float | int) -> str:
    if isinstance(number, float) and number.is_integer():
        number = int(number)
    return str(number) if isinstance(number, int) else f"{number:.10g}"


def calc(frame: MainFrame, argument: str) -> None:
    say = frame.review.speak_now
    send, text = sending(argument)
    if not text:
        say("Usage: /calc and a sum, such as /calc 12*7+3. /calc send puts the answer in the typing box.")
        return
    try:
        answer = shown(work_out(text))
    except ZeroDivisionError:
        say("That divides by zero.")
        return
    except (ValueError, OverflowError, RecursionError):
        say("That is not a sum I can work out. Use numbers with + - * / and brackets, such as 12*7+3.")
        return
    if send:
        box = frame.input_box
        box.SetValue(f"{text} = {answer}")
        box.SetInsertionPointEnd()
        box.SetFocus()
        say(f"{answer}, in the typing box.")
    else:
        say(answer)


# ---- /roll and /pick (release 3.59) ------------------------------------------------


def roll(frame: MainFrame, argument: str) -> None:
    say = frame.review.speak_now
    send, text = sending(argument)
    found = DICE.match((text or "1d6").lower().replace(" ", ""))
    count = int(found.group(1) or 1) if found else 0
    sides = int(found.group(2)) if found else 0
    if found is None or not 1 <= count <= MAX_DICE or not 2 <= sides <= MAX_SIDES:
        say(f"Usage: /roll and dice such as 2d6 or d20+3: up to {MAX_DICE} dice of 2 to {MAX_SIDES} sides.")
        return
    extra = int(found.group(3) or 0)
    rolled = [random.randint(1, sides) for _ in range(count)]
    total = sum(rolled) + extra
    name = f"{count}d{sides}{found.group(3) or ''}"
    if count == 1 and not extra:
        result = f"{name}: {total}"
    else:
        listed = (
            ", ".join(str(n) for n in rolled[:-1]) + f" and {rolled[-1]}" if count > 1 else str(rolled[0])
        )
        plus = f", {'plus' if extra > 0 else 'minus'} {abs(extra)}" if extra else ""
        result = f"{name}: {listed}{plus}, total {total}"
    if send:
        frame.commands.send_text(f"rolled {result}")
    else:
        say(result + ".")


def pick(frame: MainFrame, argument: str) -> None:
    say = frame.review.speak_now
    send, text = sending(argument)
    choices = [c.strip() for c in re.split(r",|\bor\b", text) if c.strip()][:MAX_CHOICES]
    if len(choices) < 2:
        say("Usage: /pick and two or more choices, such as /pick pizza, pasta or salad.")
        return
    chosen = random.choice(choices)
    if send:
        frame.commands.send_text(f"picked {chosen}, from {', '.join(choices)}")
    else:
        say(f"I pick {chosen}.")
