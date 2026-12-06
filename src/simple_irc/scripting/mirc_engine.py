"""The mIRC-style script engine: loading scripts, matching events, conditions,
variables and filling in %variables and $identifiers. It talks to the client
only through a host object, so it can be tested on its own."""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Any

from simple_irc.scripting.mirc_commands import ScriptCommands
from simple_irc.scripting.mirc_common import (
    _VAR,
    MAX_DEPTH,
    MAX_LOOP,
    MAX_STEPS,
    MAX_TEXT,
    Context,
    Deferred,
    Host,
    Pieces,
    ScriptError,
    Statement,
    _Break,
    _Continue,
    _Frame,
    _Halt,
    _Return,
    depth_map,
    matching_paren,
    split_top,
    to_number,
    wild_match,
)
from simple_irc.scripting.mirc_functions import FUNCTIONS
from simple_irc.scripting.mirc_parser import parse_script
from simple_irc.settings.paths import write_safely

logger = logging.getLogger(__name__)

_OP = re.compile(
    r"(?<=\s)(===|==|!=|<=|>=|<|>|!?isincs|!?isin|!?iswmcs|!?iswm|!?isnum|!?isletter)(?=\s|$)",
    re.I,
)


class ScriptEngine:
    """Loads .mrc scripts, matches events to them, and runs them.

    The $identifier functions live in mirc_functions.py and the commands in
    mirc_commands.py. This class keeps the rest: loading, events, conditions,
    variables and substitution."""

    def __init__(self, host: Host, folder: str | Path, vars_path: str | Path | None = None) -> None:
        self.host = host
        self.folder = Path(folder)
        self.vars_path = Path(vars_path) if vars_path else None
        self.scripts: dict[str, dict[str, Any]] = {}  # lower-case file name -> details
        self.globals: dict[str, str] = {}
        self.timers: dict[str, dict[str, Any]] = {}
        self.commands = ScriptCommands(self)
        self.steps = 0
        self.depth = 0
        self.dirty = False
        self.closed = False  # after close(), nothing more is saved
        self.timer_count = 0
        self.load_vars()

    def load_vars(self) -> None:
        """Read the variables scripts saved last time. A damaged file is copied
        to script_vars.broken.json first, because saving would replace it."""
        if not self.vars_path:
            return
        try:
            data = json.loads(self.vars_path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return  # nothing saved yet
        except (OSError, ValueError) as error:
            data = error
        if isinstance(data, dict):
            self.globals = {str(k): str(v) for k, v in data.items()}
            return
        # Only what kind of damage: what scripts keep in the file may be private.
        logger.warning("Script variables file is damaged (%s)", type(data).__name__)
        broken = self.vars_path.with_name(self.vars_path.stem + ".broken.json")
        try:
            shutil.copyfile(self.vars_path, broken)
            kept = f"The damaged file was kept as {broken.name}."
        except OSError:
            kept = "A copy of it could not be kept."
        self.host.report(f"The file of saved script variables is damaged, so scripts start with none. {kept}")

    def save_vars(self) -> None:
        self.dirty = False
        if not self.vars_path or self.closed:
            return  # closed: a save still waiting must not write over a restored file
        try:
            write_safely(self.vars_path, json.dumps(self.globals, indent=1))
        except OSError as error:
            logger.warning("Could not save script variables: %r", error)

    def mark_dirty(self) -> None:
        if not self.dirty:
            self.dirty = True
            self.host.schedule(2, self.save_vars)

    def script_files(self) -> list[Path]:
        try:
            paths = sorted(self.folder.iterdir(), key=lambda p: p.name)
        except OSError:
            return []
        return [p for p in paths if p.name.lower().endswith(".mrc")]

    def load_all(self) -> list[str]:
        """Load every .mrc file in the scripts folder. Returns a list of messages."""
        messages = []
        for path in self.script_files():
            messages.extend(self.load_file(path)[1])
        return messages

    def load_file(self, path: str | Path) -> tuple[bool, list[str]]:
        """Returns (loaded, messages)."""
        path = Path(path)
        name = path.name
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except ValueError:  # a name Windows cannot have, such as one with a NUL in it
            return False, [f"Could not read {name}: that is not a file name Windows allows."]
        except OSError as error:
            return False, [f"Could not read {name}: {error}"]
        try:
            aliases, events, warnings = parse_script(text)
        except ScriptError as error:
            return False, [f"{name}, line {error.line}: {error.message}"]
        self.scripts[name.lower()] = {
            "name": name,
            "path": path,
            "aliases": aliases,
            "events": events,
        }
        messages = [f"{name}, {w}" for w in warnings]
        self.fire("START", {}, only=name.lower())
        return True, messages

    def unload(self, name: str) -> bool:
        key = name.lower()
        for candidate in (key, key + ".mrc"):
            if candidate in self.scripts:
                script = self.scripts.pop(candidate)
                self.commands.stop_timers_of(script["name"])
                return True
        return False

    def unload_all(self) -> None:
        self.scripts.clear()
        for name in list(self.timers):
            self.commands.stop_timer(name)

    def reload_all(self) -> list[str]:
        self.unload_all()
        return self.load_all()

    def names(self) -> list[str]:
        return [s["name"] for s in self.scripts.values()]

    def close(self) -> None:
        for name in list(self.timers):
            self.commands.stop_timer(name)
        if self.dirty:
            self.save_vars()
        self.closed = True

    def find_alias(self, name: str) -> tuple[str, list[Statement]] | None:
        key = name.lower()
        for script in self.scripts.values():
            if key in script["aliases"]:
                return script["name"], script["aliases"][key]
        return None

    def has_alias(self, name: str) -> bool:
        return self.find_alias(name) is not None

    def report_error(self, script_name: str, error: ScriptError) -> None:
        where = f" line {error.line}" if error.line else ""
        self.host.report(f"Script error in {script_name}{where}: {error.message}")

    def run_alias_from_user(self, name: str, args: str) -> None:
        """You typed /name args. Runs it and reports problems."""
        self.steps = 0
        found = self.find_alias(name)
        if not found:
            return
        try:
            self.call_alias(name, args, {})
        except (_Halt, _Break, _Continue):
            pass
        except ScriptError as error:
            self.report_error(found[0], error)

    def call_alias(self, name: str, args: str, ctx: Context) -> str:
        found = self.find_alias(name)
        if not found:
            raise ScriptError("no alias called " + name)
        if self.depth >= MAX_DEPTH:
            raise ScriptError("aliases are calling each other too deeply")
        frame = _Frame(args.split(), ctx, found[0])
        self.depth += 1
        try:
            self.run_body(found[1], frame)
        except _Return as result:
            return result.value
        finally:
            self.depth -= 1
        return ""

    def target_matches(self, spec: str, ctx: Context) -> bool:
        chan = ctx.get("chan", "")
        for item in (spec or "*").split(","):
            item = item.strip().lower()
            if item in ("", "*"):
                return True
            if item == "#" and chan:
                return True
            if item == "?" and not chan:
                return True
            if item.startswith("#") and item == chan.lower():
                return True
        return False

    def event_matches(self, definition: dict[str, Any], ctx: Context) -> bool:
        spec = definition["spec"]
        event = definition["event"]
        if event in ("TEXT", "ACTION", "NOTICE"):
            if not wild_match(spec[0] or "*", ctx.get("text", "")):
                return False
            return self.target_matches(spec[1], ctx)
        if event == "CTCPREPLY":
            return wild_match(spec[0] or "*", ctx.get("text", ""))
        if spec:
            return self.target_matches(spec[0], ctx)
        return True

    def fire(self, event: str, ctx: Context, only: str | None = None) -> bool:
        """Run every script's handler for this event. Returns True if one used halt."""
        halted = False
        for key, script in list(self.scripts.items()):
            if only and key != only:
                continue
            for definition in script["events"]:
                if definition["event"] != event:
                    continue
                self.steps = 0
                self.depth = 0
                frame = _Frame(ctx.get("text", "").split(), ctx, script["name"])
                try:
                    if not self.event_matches(definition, ctx):
                        continue
                    self.run_body(definition["body"], frame)
                except _Halt:
                    halted = True
                except (_Return, _Break, _Continue):
                    pass
                except ScriptError as error:
                    self.report_error(script["name"], error)
                except Exception as error:
                    # Something outside any statement, such as matching the event.
                    logger.exception("Unexpected problem matching a script event")
                    self.report_error(script["name"], ScriptError(f"unexpected problem ({error!r})"))
        return halted

    def tick(self) -> None:
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise ScriptError("the script ran for too long and was stopped")

    def run_body(self, stmts: list[Statement], frame: _Frame) -> None:
        for st in stmts:
            self.tick()
            kind = st[0]
            try:
                if kind == "cmd":
                    self.commands.run_command(st[1], frame)
                elif kind == "if":
                    for condition, body in st[1]:
                        if self.condition(condition, frame):
                            self.run_body(body, frame)
                            break
                    else:
                        if st[2] is not None:
                            self.run_body(st[2], frame)
                elif kind == "while":
                    rounds = 0
                    while self.condition(st[1], frame):
                        rounds += 1
                        if rounds > MAX_LOOP:
                            raise ScriptError("a loop went round too many times")
                        self.tick()
                        try:
                            self.run_body(st[2], frame)
                        except _Continue:
                            continue
                        except _Break:
                            break
            except (_Halt, _Return, _Break, _Continue):
                raise
            except ScriptError as error:
                if error.line is None:
                    error.line = st[-1] if isinstance(st[-1], int) else None
                raise
            except Exception as error:
                # A mistake in the engine itself, or Python running out of room.
                # Stop this script, and report it like any other script error.
                logger.exception("Unexpected problem running a script")
                line = st[-1] if isinstance(st[-1], int) else None
                raise ScriptError(
                    f"the script was stopped by an unexpected problem ({error!r})", line
                ) from None

    def get_var(self, frame: _Frame, name: str) -> str:
        key = name.lower()
        if key in frame.vars:
            return frame.vars[key]
        return self.globals.get(key, "")

    def set_var(self, frame: _Frame, name: str, value: str, local: bool = False) -> None:
        key = name.lower()
        if local or key in frame.vars:
            frame.vars[key] = value
        else:
            self.globals[key] = value
            self.mark_dirty()

    def unset_var(self, frame: _Frame, name: str) -> None:
        key = name.lower()
        frame.vars.pop(key, None)
        if self.globals.pop(key, None) is not None:
            self.mark_dirty()

    def condition(self, cond: str, frame: _Frame) -> bool:
        cond = cond.strip()
        parts = split_top(cond, "||")
        if len(parts) > 1:
            return any(self.condition(p, frame) for p in parts)
        parts = split_top(cond, "&&")
        if len(parts) > 1:
            return all(self.condition(p, frame) for p in parts)
        if len(cond) > 1 and cond[0] == "!" and cond[1] in "($%":
            return not self.condition(cond[1:], frame)
        if cond.startswith("(") and matching_paren(cond, 0) == len(cond) - 1:
            return self.condition(cond[1:-1], frame)

        depth = depth_map(cond)
        for match in _OP.finditer(cond):
            if depth[match.start()] != 0:
                continue
            left = self.substitute(cond[: match.start()].strip(), frame)
            right = self.substitute(cond[match.end() :].strip(), frame)
            return self.compare(match.group(1).lower(), left, right)

        value = self.substitute(cond, frame).strip()
        return value not in ("", "0")

    def compare(self, op: str, left: str, right: str) -> bool:
        if op == "==":
            return left.lower() == right.lower()
        if op == "===":
            return left == right
        if op == "!=":
            return left.lower() != right.lower()
        if op in ("<", ">", "<=", ">="):
            a, b = to_number(left), to_number(right)
            if a is None or b is None:
                return False
            return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
        negate = op.startswith("!")
        base = op[1:] if negate else op
        if base == "isin":
            result = left.lower() in right.lower()
        elif base == "isincs":
            result = left in right
        elif base == "iswm":
            result = wild_match(left, right)
        elif base == "iswmcs":
            result = wild_match(left, right, case=True)
        elif base == "isnum":
            number = to_number(left)
            result = number is not None
            if number is not None and right.strip():
                low_high = right.split("-", 1)
                if len(low_high) == 2:
                    low, high = to_number(low_high[0]), to_number(low_high[1])
                    if low is not None and high is not None:
                        result = low <= number <= high
        elif base == "isletter":
            result = left.isalpha()
        else:
            result = False
        return (not result) if negate else result

    def substitute(self, text: str, frame: _Frame) -> str:
        """Fill in %variables and $identifiers. In a timer's command, which was
        filled in already, the text is returned as it is."""
        if frame.literal:
            return text
        return "".join(p if isinstance(p, str) else p.source for p in self.expand(text, frame))[:MAX_TEXT]

    def expand(self, text: str, frame: _Frame, defer: bool = False) -> Pieces:
        """Fill in %variables and $identifiers, giving the result in pieces.

        With defer (for a timer), each $!identifier is not worked out yet but
        kept as a Deferred piece, for when the timer fires. Without it, $! is
        just a $ sign, as in "$!me", which shows as $me."""
        if frame.literal:
            return [text]
        if re.search(r"\[\s*\$\+\s*\[", text):
            raise ScriptError(
                "variable names built with [ $+ [ ... ] ], like %x. [ $+ [ $nick ] ], are not supported yet"
            )
        out: Pieces = []
        i = 0
        n = len(text)
        while i < n:
            c = text[i]
            if c == "%":
                match = _VAR.match(text, i)
                if match:
                    out.append(self.get_var(frame, match.group(1)))
                    i = match.end()
                    continue
            elif c == "$":
                nxt = text[i + 1 : i + 2]
                if nxt == "+":
                    # $+ glues the pieces on either side together
                    while out and isinstance(out[-1], str) and out[-1][-1:] == " ":
                        out[-1] = out[-1][:-1]
                        if not out[-1]:
                            out.pop()
                    i += 2
                    while i < n and text[i] == " ":
                        i += 1
                    continue
                if nxt == "!":
                    end = self.identifier_end(text, i + 2) if defer else -1
                    if end < 0:
                        out.append("$")
                        i += 2
                    else:
                        out.append(Deferred("$" + text[i + 2 : end]))
                        i = end
                    continue
                value, i = self.read_identifier(text, i, frame)
                out.append(value)
                continue
            out.append(c)
            i += 1
            if len(out) > MAX_TEXT:
                break
        return out

    @staticmethod
    def identifier_end(text: str, start: int) -> int:
        """Where the identifier name (and any brackets after it) starting at
        text[start] ends, or -1 if no identifier starts there."""
        match = re.compile(r"\d+(-(\d+)?)?|[A-Za-z][A-Za-z0-9_.]*").match(text, start)
        if not match:
            return -1
        end = match.end()
        if text[end : end + 1] == "(" and not text[start].isdigit():
            close = matching_paren(text, end)
            if close < 0:
                raise ScriptError("missing ) after $!" + match.group(0))
            end = close + 1
        return end

    def read_identifier(self, text: str, i: int, frame: _Frame) -> tuple[str, int]:
        """Work out the identifier that starts at text[i] == "$"."""
        match = re.compile(r"\$(\d+)(-(\d+)?)?").match(text, i)
        if match:
            index = int(match.group(1))
            params = frame.params
            if match.group(2) is None:
                value = (
                    str(len(params)) if index == 0 else (params[index - 1] if index <= len(params) else "")
                )
            else:
                end = int(match.group(3)) if match.group(3) else len(params)
                value = " ".join(params[max(index, 1) - 1 : end])
            return value, match.end()

        match = re.compile(r"\$([A-Za-z][A-Za-z0-9_.]*)").match(text, i)
        if not match:
            return "$", i + 1
        name = match.group(1).lower()
        end = match.end()
        args: list[str] | None = None
        if text[end : end + 1] == "(":
            close = matching_paren(text, end)
            if close < 0:
                raise ScriptError("missing ) after $" + name)
            raw_args = text[end + 1 : close]
            end = close + 1
            if name == "iif":
                parts = split_top(raw_args, ",")
                if len(parts) < 2:
                    raise ScriptError("$iif needs a condition and a value")
                chosen = parts[1] if self.condition(parts[0], frame) else (parts[2] if len(parts) > 2 else "")
                return self.substitute(chosen, frame), end
            args = [self.substitute(a, frame) for a in split_top(raw_args, ",")]
        return self.call_function(name, args, frame), end

    def call_function(self, name: str, args: list[str] | None, frame: _Frame) -> str:
        ctx = frame.ctx
        if args is None:
            if name in ("nick", "chan", "target", "text", "knick", "newnick", "reason"):
                return ctx.get(name, "")
            simple = {
                "me": self.host.my_nick,
                "server": self.host.server_name,
                "network": self.host.network_name,
                "active": self.host.active_channel,
                "time": lambda: time.strftime("%H:%M:%S"),
                "date": lambda: time.strftime("%d/%m/%Y"),
                "ctime": lambda: str(int(time.time())),
                "ticks": lambda: str(int(time.monotonic() * 1000)),
                "true": lambda: "1",
                "false": lambda: "0",
                "null": lambda: "",
                "version": lambda: "SimpleIRC",
            }
            if name in simple:
                return simple[name]()
        handler = FUNCTIONS.get(name)
        if handler is not None and args is not None:
            return handler(args)
        if self.has_alias(name):
            return self.call_alias(name, " ".join(args or []), ctx)
        raise ScriptError("unknown identifier $" + name + ("()" if args is not None else ""))
