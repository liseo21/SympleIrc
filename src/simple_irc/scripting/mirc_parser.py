"""Reading a script file. Turns the text of a .mrc file into aliases and events
the engine can run. Nothing here runs a script."""

import re
from typing import Any

from simple_irc.scripting.mirc_common import ScriptError, Statement, matching_paren

Token = tuple[str, str, int]  # (kind, text, line number)

# How many ":" separated fields each event has before its commands.
EVENT_FIELDS = {
    "TEXT": 2,
    "ACTION": 2,
    "NOTICE": 2,  # match text, target
    "JOIN": 1,
    "PART": 1,
    "KICK": 1,
    "INVITE": 1,
    "CTCPREPLY": 1,  # match text, such as VERSION*
    "INPUT": 1,  # target
    "QUIT": 0,
    "NICK": 0,
    "CONNECT": 0,
    "DISCONNECT": 0,
    "NOTIFY": 0,  # someone on your friends list came online
    "UNOTIFY": 0,  # ...or went offline
    "START": 0,
}


_BRACE = re.compile(r"(?:(?<=\s)|(?<=:)|^)([{}])(?=\s|$)")


_PIPE = re.compile(r"(?<!\|)\|(?!\|)")


def tokenize_script(text: str) -> list[Token]:
    """Break a script into ("text", words, line), ("{", "", line) and ("}", "", line)."""
    tokens: list[Token] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        pieces = []
        position = 0
        for match in _BRACE.finditer(line):
            pieces.append(("text", line[position : match.start()]))
            pieces.append((match.group(1), ""))
            position = match.end()
        pieces.append(("text", line[position:]))
        for kind, chunk in pieces:
            if kind != "text":
                tokens.append((kind, "", number))
                continue
            for statement in _PIPE.split(chunk):
                statement = statement.strip()
                if statement:
                    tokens.append(("text", statement, number))
    return tokens


class _Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.t = tokens
        self.i = 0

    def peek(self) -> Token | None:
        return self.t[self.i] if self.i < len(self.t) else None

    def expect_close(self, line: int) -> None:
        if self.i >= len(self.t) or self.t[self.i][0] != "}":
            raise ScriptError("a { was never closed with }", line)
        self.i += 1

    def parse_statements(self) -> list[Statement]:
        stmts = []
        while self.i < len(self.t):
            kind, value, line = self.t[self.i]
            if kind == "}":
                break
            if kind == "{":
                self.i += 1
                stmts.extend(self.parse_statements())
                self.expect_close(line)
                continue
            self.i += 1
            stmts.append(self.parse_one(value, line))
        return stmts

    def parse_body(self, rest: str, line: int) -> list[Statement]:
        if rest:
            return [self.parse_one(rest, line)]
        nxt = self.peek()
        if nxt and nxt[0] == "{":
            self.i += 1
            body = self.parse_statements()
            self.expect_close(line)
            return body
        raise ScriptError("expected a command or { here", line)

    def parse_one(self, text: str, line: int) -> Statement:
        match = re.match(r"(if|elseif|while)\s*\(", text, re.I)
        if match:
            word = match.group(1).lower()
            start = match.end() - 1
            end = matching_paren(text, start)
            if end < 0:
                raise ScriptError("missing ) in " + word, line)
            condition = text[start + 1 : end]
            body = self.parse_body(text[end + 1 :].strip(), line)
            if word == "while":
                return ("while", condition, body, line)
            if word == "elseif":
                raise ScriptError("elseif without an if", line)
            branches = [(condition, body)]
            else_body = None
            while True:
                nxt = self.peek()
                if not nxt or nxt[0] != "text":
                    break
                nt, nline = nxt[1], nxt[2]
                m2 = re.match(r"elseif\s*\(", nt, re.I)
                if m2:
                    self.i += 1
                    s = m2.end() - 1
                    e = matching_paren(nt, s)
                    if e < 0:
                        raise ScriptError("missing ) in elseif", nline)
                    branches.append((nt[s + 1 : e], self.parse_body(nt[e + 1 :].strip(), nline)))
                    continue
                if re.match(r"else\b", nt, re.I):
                    self.i += 1
                    else_body = self.parse_body(nt[4:].strip(), nline)
                break
            return ("if", branches, else_body, line)
        if re.match(r"else\b", text, re.I):
            raise ScriptError("else without an if", line)
        return ("cmd", text, line)

    def parse_header_body(self, rest: str, line: int) -> list[Statement]:
        """The commands that belong to an alias or event header."""
        if rest:
            body = [self.parse_one(rest, line)]
            while self.i < len(self.t) and self.t[self.i][0] == "text" and self.t[self.i][2] == line:
                body.append(self.parse_one(self.t[self.i][1], line))
                self.i += 1
            return body
        nxt = self.peek()
        if nxt and nxt[0] == "{":
            self.i += 1
            body = self.parse_statements()
            self.expect_close(line)
            return body
        raise ScriptError("expected a command or { after this line", line)

    def skip_header_body(self, rest: str, line: int) -> None:
        """Skip over something we do not support, including its { } block."""
        if rest.strip():
            while self.i < len(self.t) and self.t[self.i][0] == "text" and self.t[self.i][2] == line:
                self.i += 1
            return
        nxt = self.peek()
        if nxt and nxt[0] == "{":
            depth = 0
            while self.i < len(self.t):
                kind = self.t[self.i][0]
                self.i += 1
                if kind == "{":
                    depth += 1
                elif kind == "}":
                    depth -= 1
                    if depth == 0:
                        return
            raise ScriptError("a { was never closed with }", line)
        while self.i < len(self.t) and self.t[self.i][0] == "text" and self.t[self.i][2] == line:
            self.i += 1


def parse_script(text: str) -> tuple[dict[str, list[Statement]], list[dict[str, Any]], list[str]]:
    """Returns (aliases, events, warnings). Raises ScriptError for broken scripts."""
    tokens = tokenize_script(text)
    parser = _Parser(tokens)
    aliases: dict[str, list[Statement]] = {}
    events: list[dict[str, Any]] = []
    warnings: list[str] = []
    while parser.i < len(tokens):
        kind, value, line = tokens[parser.i]
        if kind != "text":
            raise ScriptError("unexpected " + kind, line)
        parser.i += 1

        match = re.match(r"alias\s+(?:-\w+\s+)*(\S+)\s*(.*)$", value, re.I)
        if match:
            name = match.group(1).lower().lstrip("/.")
            aliases[name] = parser.parse_header_body(match.group(2).strip(), line)
            continue

        match = re.match(r"on\s+(\S+?):(\w+):(.*)$", value, re.I)
        if match:
            event = match.group(2).upper()
            fields = EVENT_FIELDS.get(event)
            if fields is None:
                warnings.append(f"line {line}: skipped, the {event} event is not supported")
                parser.skip_header_body("", line)
                continue
            remainder = match.group(3)
            if fields == 0:
                spec, rest = [], remainder
            else:
                pieces = remainder.split(":", fields)
                pieces += [""] * (fields + 1 - len(pieces))
                spec, rest = [p.strip() for p in pieces[:fields]], pieces[fields]
            body = parser.parse_header_body(rest.strip(), line)
            events.append({"event": event, "spec": spec, "body": body, "line": line})
            continue

        word = value.split(None, 1)[0].lower()
        if word in ("menu", "dialog", "raw", "ctcp", "on", "signal", "timer"):
            warnings.append(f"line {line}: skipped, {word} blocks are not supported")
            parser.skip_header_body("", line)
        else:
            warnings.append(f"line {line}: ignored: {value[:40]}")
            parser.skip_header_body("x", line)
    return aliases, events, warnings
