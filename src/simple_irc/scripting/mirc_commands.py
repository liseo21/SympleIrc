"""The commands a script can use, such as msg, echo, set, inc and timer. Each
one is a method called cmd_NAME. Scripts can only do what is listed here."""

import contextlib
import re

from simple_irc.scripting.mirc_common import (
    _VAR,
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


class MircCommandsMixin:
    """Running one script command."""

    def unescape(self, text: str) -> str:
        return text.replace("\x01", "$").replace("\x02", "%").replace("\x03", "$")

    def run_command(self, text: str, frame: _Frame) -> None:
        text = text.strip()
        while text and text[0] in "/.":
            text = text[1:]
        if not text:
            return
        match = re.match(r"(\S+)\s*(.*)$", text, re.S)
        word, raw = match.group(1), match.group(2)
        cmd = word.lower()

        if cmd == "timers":
            self.cmd_timers(raw)
            return
        if cmd.startswith("timer"):
            self.cmd_timer(cmd[5:], raw, frame)
            return
        if cmd in ("set", "unset", "inc", "dec", "var"):
            getattr(self, "cmd_" + cmd)(frame, raw)
            return

        handler = getattr(self, "cmd_" + cmd, None) if re.fullmatch(r"[a-z]+", cmd) else None
        rest = self.unescape(self.substitute(raw, frame))
        if handler is not None:
            handler(frame, rest)
            return
        if self.has_alias(cmd):
            self.call_alias(cmd, rest, frame.ctx)
            return
        raise ScriptError("unknown command: " + word)

    @staticmethod
    def _target_text(rest: str, command: str) -> tuple[str, str]:
        target, _, text = rest.partition(" ")
        if not target or not text.strip():
            raise ScriptError(f"{command} needs a name or channel, then the text")
        return target, text.strip()

    def _where(self, frame: _Frame) -> str:
        target = frame.ctx.get("target") or self.host.active_channel()
        if not target:
            raise ScriptError("there is nowhere to send that: you are not in a channel")
        return target

    def cmd_echo(self, frame: _Frame, rest: str) -> None:
        self.host.echo(strip_flags(rest))

    def cmd_msg(self, frame: _Frame, rest: str) -> None:
        self.host.send_message(*self._target_text(strip_flags(rest), "msg"))

    def cmd_say(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("say needs some text")
        self.host.send_message(self._where(frame), rest.strip())

    def cmd_me(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("me needs some text")
        self.host.send_action(self._where(frame), rest.strip())

    def cmd_describe(self, frame: _Frame, rest: str) -> None:
        self.host.send_action(*self._target_text(rest, "describe"))

    def cmd_notice(self, frame: _Frame, rest: str) -> None:
        self.host.send_notice(*self._target_text(rest, "notice"))

    def cmd_speak(self, frame: _Frame, rest: str) -> None:
        self.host.speak(rest)

    def cmd_splay(self, frame: _Frame, rest: str) -> None:
        self.host.play(strip_flags(rest).strip())

    def cmd_join(self, frame: _Frame, rest: str) -> None:
        self.host.client_command("/join " + rest)

    def cmd_part(self, frame: _Frame, rest: str) -> None:
        self.host.client_command("/part " + rest)

    def cmd_nick(self, frame: _Frame, rest: str) -> None:
        self.host.client_command("/nick " + rest)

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
            channel = self.host.active_channel()
            victim = words[0]
            reason = rest.split(None, 1)[1] if len(words) > 1 else ""
            if not channel:
                raise ScriptError("kick: you are not in a channel")
        self.host.raw(f"KICK {channel} {victim}" + (" :" + reason if reason else ""))

    def cmd_mode(self, frame: _Frame, rest: str) -> None:
        rest = rest.strip()
        if rest[:1] in ("+", "-"):
            channel = self.host.active_channel()
            if not channel:
                raise ScriptError("mode: you are not in a channel")
            rest = channel + " " + rest
        self.host.raw("MODE " + rest)

    def cmd_topic(self, frame: _Frame, rest: str) -> None:
        rest = rest.strip()
        if rest[:1] in ("#", "&"):
            channel, _, text = rest.partition(" ")
        else:
            channel, text = self.host.active_channel(), rest
        if not channel:
            raise ScriptError("topic: you are not in a channel")
        self.host.raw("TOPIC " + channel + (" :" + text if text else ""))

    def cmd_invite(self, frame: _Frame, rest: str) -> None:
        words = rest.split()
        if not words:
            raise ScriptError("invite needs a nickname")
        channel = words[1] if len(words) > 1 else self.host.active_channel()
        if not channel:
            raise ScriptError("invite: you are not in a channel")
        self.host.raw(f"INVITE {words[0]} {channel}")

    def cmd_whois(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("whois needs a nickname")
        self.host.raw("WHOIS " + rest.strip().split()[0])

    def cmd_raw(self, frame: _Frame, rest: str) -> None:
        if not rest.strip():
            raise ScriptError("raw needs a line to send")
        self.host.raw(rest.strip())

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
        self.set_var(frame, name, self.unescape(self.substitute(value, frame)))

    def cmd_var(self, frame: _Frame, raw: str) -> None:
        name, value = self._var_target(raw, "var")
        if value.startswith("="):
            value = value[1:].strip()
        self.set_var(frame, name, self.unescape(self.substitute(value, frame)), local=True)

    def cmd_unset(self, frame: _Frame, raw: str) -> None:
        raw = strip_flags(raw.strip())
        found = False
        for match in _VAR.finditer(raw):
            self.unset_var(frame, match.group(1))
            found = True
        if not found:
            raise ScriptError("unset needs a %variable name")

    def _change(self, frame: _Frame, raw: str, sign: int, command: str) -> None:
        name, amount_text = self._var_target(raw, command)
        amount = to_number(self.substitute(amount_text, frame)) if amount_text else 1
        current = to_number(self.get_var(frame, name) or "0")
        if amount is None or current is None:
            raise ScriptError(f"{command} needs numbers")
        self.set_var(frame, name, fmt_num(current + sign * amount))

    def cmd_inc(self, frame: _Frame, raw: str) -> None:
        self._change(frame, raw, 1, "inc")

    def cmd_dec(self, frame: _Frame, raw: str) -> None:
        self._change(frame, raw, -1, "dec")

    def cmd_timers(self, raw: str) -> None:
        if raw.strip().lower() == "off":
            for name in list(self.timers):
                self.stop_timer(name)
            return
        raise ScriptError("use /timers off to stop every timer")

    def stop_timer(self, name: str) -> None:
        state = self.timers.pop(name, None)
        if state and state["handle"] is not None:
            with contextlib.suppress(Exception):
                state["handle"].Stop()

    def cmd_timer(self, suffix: str, raw: str, frame: _Frame) -> None:
        rest = strip_flags(self.substitute(raw, frame).strip())
        parts = rest.split(None, 2)
        name = suffix.lower()
        if parts and parts[0].lower() == "off":
            if not name:
                raise ScriptError("timer off needs a name, like /timerNAME off")
            self.stop_timer(name)
            return
        if len(parts) < 3:
            raise ScriptError("a timer needs: repeats, seconds, then a command")
        repeats, interval = to_number(parts[0]), to_number(parts[1])
        if repeats is None or interval is None or repeats < 0:
            raise ScriptError("a timer needs a number of repeats and a number of seconds")
        repeats = int(repeats)
        interval = max(float(interval), 0.5)
        if not name:
            self.timer_count += 1
            name = f"auto{self.timer_count}"
        if name not in self.timers and len(self.timers) >= MAX_TIMERS:
            raise ScriptError("too many timers are running")
        self.stop_timer(name)
        # Anything typed by other people stays plain text. Only $! is left to run later.
        command = parts[2].replace("$", "\x01").replace("%", "\x02").replace("\x03", "$")
        state = {"left": repeats, "handle": None}
        script = frame.script

        def run_timer() -> None:
            if self.timers.get(name) is not state:
                return
            state["handle"] = None
            self.steps = 0
            self.depth = 0
            try:
                self.run_command(command, _Frame([], {}, script))
            except (_Halt, _Return, _Break, _Continue):
                pass
            except ScriptError as error:
                self.report_error(script, error)
            if repeats == 0:
                state["handle"] = self.host.schedule(interval, run_timer)
                return
            state["left"] -= 1
            if state["left"] > 0:
                state["handle"] = self.host.schedule(interval, run_timer)
            else:
                self.timers.pop(name, None)

        self.timers[name] = state
        state["handle"] = self.host.schedule(interval, run_timer)
