"""The commands a script can use, such as msg, echo, set, inc and timer. Each
one is a method called cmd_NAME. Scripts can only do what is listed here."""

from __future__ import annotations

import contextlib
import logging
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from simple_irc.scripting.mirc_common import (
    _VAR,
    MAX_INTERVAL,
    MAX_TEXT,
    MAX_TIMERS,
    ScriptError,
    _Break,
    _Continue,
    _Frame,
    _Halt,
    _Return,
    fmt_num,
    strip_flags,
    to_number,
)

if TYPE_CHECKING:
    from simple_irc.scripting.mirc_engine import ScriptEngine

logger = logging.getLogger(__name__)

# Commands that fill in %variables and $identifiers themselves, because part of
# what follows them is a variable name, not a value.
RAW_COMMANDS = ("set", "unset", "inc", "dec", "var")


class ScriptCommands:
    """Running one script command, for one engine."""

    def __init__(self, engine: ScriptEngine) -> None:
        self.engine = engine
        # Every command a script can use, by name: each is a method called cmd_NAME.
        self.table: dict[str, Callable[[_Frame, str], None]] = {
            name[4:]: getattr(self, name)
            for name in dir(self)
            if name.startswith("cmd_") and name not in ("cmd_timer", "cmd_timers")
        }

    def run_command(self, text: str, frame: _Frame) -> None:
        text = text.strip()
        while text and text[0] in "/.":
            text = text[1:]
        if not text:
            return
        word, raw = re.split(r"\s+", text, maxsplit=1) if re.search(r"\s", text) else (text, "")
        cmd = word.lower()

        if cmd == "timers":
            self.cmd_timers(raw)
            return
        if cmd.startswith("timer"):
            self.cmd_timer(cmd[5:], raw, frame)
            return
        handler = self.table.get(cmd)
        if cmd in RAW_COMMANDS and handler is not None:
            handler(frame, raw)
            return

        rest = self.engine.substitute(raw, frame)
        if handler is not None:
            handler(frame, rest)
            return
        if self.engine.has_alias(cmd):
            self.engine.call_alias(cmd, rest, frame.ctx)
            return
        raise ScriptError("unknown command: " + word)

    @staticmethod
    def _target_text(rest: str, command: str) -> tuple[str, str]:
        target, _, text = rest.partition(" ")
        if not target or not text.strip():
            raise ScriptError(f"{command} needs a name or channel, then the text")
        return target, text.strip()

    def _where(self, frame: _Frame) -> str:
        target = frame.ctx.get("target") or self.engine.host.active_channel()
        if not target:
            raise ScriptError("there is nowhere to send that: you are not in a channel")
        return target

    def cmd_echo(self, frame: _Frame, rest: str) -> None:
        self.engine.host.echo(strip_flags(rest))

    def cmd_msg(self, frame: _Frame, rest: str) -> None:
        self.engine.host.send_message(*self._target_text(strip_flags(rest), "msg"))

    def cmd_say(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("say needs some text")
        self.engine.host.send_message(self._where(frame), rest.strip())

    def cmd_me(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("me needs some text")
        self.engine.host.send_action(self._where(frame), rest.strip())

    def cmd_describe(self, frame: _Frame, rest: str) -> None:
        self.engine.host.send_action(*self._target_text(rest, "describe"))

    def cmd_notice(self, frame: _Frame, rest: str) -> None:
        self.engine.host.send_notice(*self._target_text(rest, "notice"))

    def cmd_speak(self, frame: _Frame, rest: str) -> None:
        self.engine.host.speak(rest)

    def cmd_splay(self, frame: _Frame, rest: str) -> None:
        self.engine.host.play(strip_flags(rest).strip())

    @staticmethod
    def _one_channel(rest: str, command: str) -> str:
        # A comma would name several channels, and "JOIN 0" leaves every channel,
        # so text from chat could make you leave or join more than the script meant.
        if "," in rest:
            raise ScriptError(f"{command} takes one channel at a time")
        return rest.strip()

    def cmd_join(self, frame: _Frame, rest: str) -> None:
        self.engine.host.client_command("/join " + self._one_channel(rest, "join"))

    def cmd_part(self, frame: _Frame, rest: str) -> None:
        self.engine.host.client_command("/part " + self._one_channel(rest, "part"))

    def cmd_nick(self, frame: _Frame, rest: str) -> None:
        self.engine.host.client_command("/nick " + rest)

    def cmd_kick(self, frame: _Frame, rest: str) -> None:
        words = rest.split(None, 2)
        if not words:
            raise ScriptError("kick needs a nickname")
        if words[0][0] in "#&":
            if len(words) < 2:
                raise ScriptError("kick needs a nickname")
            channel, victim = words[0], words[1]
            reason = words[2] if len(words) > 2 else ""
        else:
            channel = self.engine.host.active_channel()
            victim = words[0]
            reason = rest.split(None, 1)[1] if len(words) > 1 else ""
            if not channel:
                raise ScriptError("kick: you are not in a channel")
        self.engine.host.raw(f"KICK {channel} {victim}" + (" :" + reason if reason else ""))

    def cmd_mode(self, frame: _Frame, rest: str) -> None:
        rest = rest.strip()
        if rest[:1] in ("+", "-"):
            channel = self.engine.host.active_channel()
            if not channel:
                raise ScriptError("mode: you are not in a channel")
            rest = channel + " " + rest
        self.engine.host.raw("MODE " + rest)

    def cmd_topic(self, frame: _Frame, rest: str) -> None:
        rest = rest.strip()
        if rest[:1] in ("#", "&"):
            channel, _, text = rest.partition(" ")
        else:
            channel, text = self.engine.host.active_channel(), rest
        if not channel:
            raise ScriptError("topic: you are not in a channel")
        self.engine.host.raw("TOPIC " + channel + (" :" + text if text else ""))

    def cmd_invite(self, frame: _Frame, rest: str) -> None:
        words = rest.split()
        if not words:
            raise ScriptError("invite needs a nickname")
        channel = words[1] if len(words) > 1 else self.engine.host.active_channel()
        if not channel:
            raise ScriptError("invite: you are not in a channel")
        self.engine.host.raw(f"INVITE {words[0]} {channel}")

    def cmd_whois(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("whois needs a nickname")
        self.engine.host.raw("WHOIS " + rest.strip().split()[0])

    def cmd_ctcp(self, frame: _Frame, rest: str) -> None:
        """ctcp nick request [text]: ask someone, as /ctcp does. The answer comes
        back as a CTCPREPLY event. One person at a time, so it cannot flood many."""
        words = rest.split(None, 2)
        if len(words) < 2:
            raise ScriptError("ctcp needs a nickname, then the request, such as: ctcp $nick version")
        if "," in words[0]:
            raise ScriptError("ctcp asks one person at a time")
        self.engine.host.client_command("/ctcp " + " ".join(words))

    def cmd_raw(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("raw needs a line to send")
        self.engine.host.raw_line(rest.strip(), frame.script)  # it may ask you first

    cmd_quote = cmd_raw

    def cmd_halt(self, frame: _Frame, rest: str) -> None:
        raise _Halt()

    def cmd_return(self, frame: _Frame, rest: str) -> None:
        raise _Return(rest)

    def cmd_break(self, frame: _Frame, rest: str) -> None:
        raise _Break()

    def cmd_continue(self, frame: _Frame, rest: str) -> None:
        raise _Continue()

    def _var_target(self, raw: str, command: str) -> tuple[str, str]:
        raw = strip_flags(raw.strip())
        match = _VAR.match(raw)
        if not match:
            raise ScriptError(f"{command} needs a %variable name")
        return match.group(1), raw[match.end() :].strip()

    def cmd_set(self, frame: _Frame, raw: str) -> None:
        name, value = self._var_target(raw, "set")
        self.engine.set_var(frame, name, self.engine.substitute(value, frame))

    def cmd_var(self, frame: _Frame, raw: str) -> None:
        name, value = self._var_target(raw, "var")
        if value.startswith("="):
            value = value[1:].strip()
        self.engine.set_var(frame, name, self.engine.substitute(value, frame), local=True)

    def cmd_unset(self, frame: _Frame, raw: str) -> None:
        raw = strip_flags(raw.strip())
        found = False
        for match in _VAR.finditer(raw):
            self.engine.unset_var(frame, match.group(1))
            found = True
        if not found:
            raise ScriptError("unset needs a %variable name")

    def _change(self, frame: _Frame, raw: str, sign: int, command: str) -> None:
        name, amount_text = self._var_target(raw, command)
        amount = to_number(self.engine.substitute(amount_text, frame)) if amount_text else 1
        current = to_number(self.engine.get_var(frame, name) or "0")
        if amount is None or current is None:
            raise ScriptError(f"{command} needs numbers")
        self.engine.set_var(frame, name, fmt_num(current + sign * amount))

    def cmd_inc(self, frame: _Frame, raw: str) -> None:
        self._change(frame, raw, 1, "inc")

    def cmd_dec(self, frame: _Frame, raw: str) -> None:
        self._change(frame, raw, -1, "dec")

    def cmd_timers(self, raw: str) -> None:
        if raw.strip().lower() == "off":
            for name in list(self.engine.timers):
                self.stop_timer(name)
            return
        raise ScriptError("use /timers off to stop every timer")

    def stop_timers_of(self, script: str) -> None:
        """Stop every timer that this script started."""
        for name, state in list(self.engine.timers.items()):
            if state["script"] == script.lower():
                self.stop_timer(name)

    def stop_timer(self, name: str) -> None:
        state = self.engine.timers.pop(name, None)
        if state and state["handle"] is not None:
            with contextlib.suppress(Exception):
                state["handle"].Stop()

    def cmd_timer(self, suffix: str, raw: str, frame: _Frame) -> None:
        engine = self.engine
        words = strip_flags(raw.strip()).split(None, 2)
        name = suffix.lower()
        first = engine.substitute(words[0], frame).strip() if words else ""
        if first.lower() == "off":
            if not name:
                raise ScriptError("timer off needs a name, like /timerNAME off")
            self.stop_timer(name)
            return
        if len(words) < 3:
            raise ScriptError("a timer needs: repeats, seconds, then a command")
        repeats, interval = to_number(first), to_number(engine.substitute(words[1], frame).strip())
        if repeats is None or interval is None or repeats < 0:
            raise ScriptError("a timer needs a number of repeats and a number of seconds")
        if interval > MAX_INTERVAL:
            raise ScriptError("a timer can wait at most a week between runs")
        repeats = int(repeats)
        interval = max(float(interval), 0.5)
        if not name:
            engine.timer_count += 1
            name = f"auto{engine.timer_count}"
        if name not in engine.timers and len(engine.timers) >= MAX_TIMERS:
            raise ScriptError("too many timers are running")
        self.stop_timer(name)
        # The command is filled in now, except each $!identifier, which is worked
        # out every time the timer fires. What was filled in now is never looked
        # at again, so text typed by other people can never run as part of a script.
        pieces = engine.expand(words[2], frame, defer=True)
        script = frame.script
        state: dict[str, Any] = {"left": repeats, "handle": None, "script": script.lower()}

        def run_timer() -> None:
            if engine.timers.get(name) is not state:
                return
            state["handle"] = None
            self.engine.steps = 0
            self.engine.depth = 0
            try:
                later = _Frame([], {}, script)
                command = "".join(
                    piece if isinstance(piece, str) else engine.substitute(piece.source, later)
                    for piece in pieces
                )
                self.run_command(command[:MAX_TEXT], _Frame([], {}, script, literal=True))
            except (_Halt, _Return, _Break, _Continue):
                pass
            except ScriptError as error:
                self.engine.report_error(script, error)
            except Exception as error:
                logger.exception("Unexpected problem in a script timer")
                self.engine.report_error(script, ScriptError(f"unexpected problem in a timer ({error!r})"))
            if repeats == 0:
                state["handle"] = self.engine.host.schedule(interval, run_timer)
                return
            state["left"] -= 1
            if state["left"] > 0:
                state["handle"] = self.engine.host.schedule(interval, run_timer)
            else:
                self.engine.timers.pop(name, None)

        state["handle"] = self.engine.host.schedule(interval, run_timer)
        self.engine.timers[name] = state
