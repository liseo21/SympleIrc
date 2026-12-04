"""The mIRC-style script engine (mirc_parser.py, mirc_engine.py,
mirc_commands.py, mirc_functions.py, mirc_common.py).

The engine only talks to the client through a host object, so these tests
use a fake host that records what a script asked for."""

import json
import os
import tempfile
import unittest

import support  # noqa: F401

from simple_irc.scripting.mirc_common import ScriptError, safe_calc, wild_match
from simple_irc.scripting.mirc_engine import ScriptEngine
from simple_irc.scripting.mirc_functions import FUNCTIONS
from simple_irc.scripting.mirc_parser import parse_script


class FakeTimer:
    def __init__(self, host, seconds, function):
        self.host, self.seconds, self.function = host, seconds, function
        self.stopped = False

    def Stop(self):
        self.stopped = True


class FakeHost:
    def __init__(self):
        self.echoes, self.reports, self.sent, self.raws = [], [], [], []
        self.commands, self.spoken, self.played = [], [], []
        self.timers = []
        self.nick, self.network, self.channel = "Apple", "Libera", "#test"

    def echo(self, text):
        self.echoes.append(text)

    def report(self, text):
        self.reports.append(text)

    def send_message(self, target, text):
        self.sent.append(("msg", target, text))

    def send_action(self, target, text):
        self.sent.append(("action", target, text))

    def send_notice(self, target, text):
        self.sent.append(("notice", target, text))

    def raw(self, line):
        self.raws.append(line)

    def client_command(self, line):
        self.commands.append(line)

    def speak(self, text):
        self.spoken.append(text)

    def play(self, name):
        self.played.append(name)

    def my_nick(self):
        return self.nick

    def server_name(self):
        return "irc.libera.chat"

    def network_name(self):
        return self.network

    def active_channel(self):
        return self.channel

    def schedule(self, seconds, function):
        timer = FakeTimer(self, seconds, function)
        self.timers.append(timer)
        return timer

    def run_timers(self):
        """Fire every timer that is due now (each one once)."""
        due, self.timers = self.timers, []
        for timer in due:
            if not timer.stopped:
                timer.function()


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="scripts-", dir=support.TEST_APPDATA)
        self.vars_path = os.path.join(self.folder, "vars.json")
        self.host = FakeHost()
        self.engine = ScriptEngine(self.host, self.folder, self.vars_path)

    def load(self, text, name="test.mrc"):
        path = os.path.join(self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        loaded, messages = self.engine.load_file(path)
        return loaded, messages

    def text_event(self, text, nick="bob", chan="#test"):
        ctx = {"nick": nick, "chan": chan, "target": chan or nick, "text": text, "server": "Libera"}
        return self.engine.fire("TEXT", ctx)

    def alias(self, line):
        name, _, args = line.partition(" ")
        self.engine.run_alias_from_user(name, args)


class ParserTests(unittest.TestCase):
    def test_aliases_and_events(self):
        aliases, events, warnings = parse_script(
            "alias hi echo hello\non *:TEXT:*hi*:#:{\n  echo a\n  echo b\n}\non 1:JOIN:#chan:echo joined\n"
        )
        self.assertEqual(list(aliases), ["hi"])
        self.assertEqual([e["event"] for e in events], ["TEXT", "JOIN"])
        self.assertEqual(events[0]["spec"], ["*hi*", "#"])
        self.assertEqual(len(events[0]["body"]), 2)
        self.assertEqual(warnings, [])

    def test_unsupported_things_are_warned_with_line_numbers(self):
        _, _, warnings = parse_script(
            "menu channel {\n  item:echo x\n}\non *:DCC:*:{\n echo x\n}\nsomething odd\n"
        )
        self.assertEqual(
            warnings,
            [
                "line 1: skipped, menu blocks are not supported",
                "line 4: skipped, the DCC event is not supported",
                "line 7: ignored: something odd",
            ],
        )

    def test_unclosed_brace(self):
        with self.assertRaises(ScriptError) as caught:
            parse_script("alias x {\n echo hi\n")
        self.assertEqual(caught.exception.line, 1)

    def test_else_without_if(self):
        with self.assertRaises(ScriptError):
            parse_script("alias x {\n else echo hi\n}\n")

    def test_pipes_split_commands(self):
        aliases, _, _ = parse_script("alias x echo a | echo b")
        self.assertEqual(len(aliases["x"]), 2)

    def test_comments_and_blank_lines(self):
        aliases, events, warnings = parse_script("; a note\n\n   ; another\n")
        self.assertEqual((aliases, events, warnings), ({}, [], []))

    def test_example_script_loads_cleanly(self):
        from simple_irc.scripting.script_host import EXAMPLE_SCRIPT

        aliases, events, warnings = parse_script(EXAMPLE_SCRIPT)
        self.assertEqual(sorted(aliases), ["double", "hi", "remind"])
        self.assertEqual(len(events), 4)
        self.assertEqual(warnings, [])


class AliasTests(EngineTestCase):
    def test_echo_with_parameters_and_identifiers(self):
        self.load("alias hi echo Hello $1, welcome to $network")
        self.alias("hi bob")
        self.assertEqual(self.host.echoes, ["Hello bob, welcome to Libera"])

    def test_return_value_used_as_identifier(self):
        self.load("alias double return $calc($1 * 2)\nalias show echo $double(21)")
        self.alias("show")
        self.assertEqual(self.host.echoes, ["42"])

    def test_parameter_ranges(self):
        self.load("alias p echo $0 / $2 / $2- / $1-2 / $5")
        self.alias("p a b c")
        self.assertEqual(self.host.echoes, ["3 / b / b c / a b / "])

    def test_glue(self):
        self.load("alias g echo a $+ b $+ $1")
        self.alias("g c")
        self.assertEqual(self.host.echoes, ["abc"])

    def test_unknown_command_reports_line(self):
        self.load("alias bad {\n  echo ok\n  frobnicate\n}")
        self.alias("bad")
        self.assertEqual(self.host.echoes, ["ok"])
        self.assertEqual(self.host.reports, ["Script error in test.mrc line 3: unknown command: frobnicate"])

    def test_aliases_calling_too_deeply(self):
        self.load("alias loop loop")
        self.alias("loop")
        self.assertIn("too deeply", self.host.reports[0])

    def test_has_alias_and_unload(self):
        self.load("alias hi echo hi")
        self.assertTrue(self.engine.has_alias("HI"))
        self.assertTrue(self.engine.unload("test"))
        self.assertFalse(self.engine.has_alias("hi"))

    def test_built_variable_names_are_reported(self):
        self.load("alias v echo %x. [ $+ [ $nick ] ]")
        self.alias("v")
        self.assertIn("not supported yet", self.host.reports[0])


class ControlFlowTests(EngineTestCase):
    def test_if_elseif_else(self):
        self.load(
            "alias c {\n"
            "  if ($1 == 1) { echo one }\n"
            "  elseif ($1 == 2) { echo two }\n"
            "  else { echo other }\n"
            "}"
        )
        for arg in ("1", "2", "3"):
            self.alias("c " + arg)
        self.assertEqual(self.host.echoes, ["one", "two", "other"])

    def test_operators(self):
        cases = [
            ("abc == ABC", True),
            ("abc === ABC", False),
            ("a != b", True),
            ("2 < 10", True),
            ("x < 10", False),
            ("5 >= 5", True),
            ("ell isin hello", True),
            ("ELL isincs hello", False),
            ("h*o iswm hello", True),
            ("5 isnum 1-10", True),
            ("abc isnum", False),
            ("abc isletter", True),
            ("x !isin abc", True),
            ("(1 == 1) && (2 == 3)", False),
            ("(1 == 1) || (2 == 3)", True),
            ("$true", True),
            ("0", False),
            ("!$false", True),
        ]
        for condition, expected in cases:
            self.engine.scripts.clear()
            self.host.echoes.clear()
            self.load(f"alias t if ({condition}) {{ echo yes }} | else {{ echo no }}")
            self.alias("t")
            self.assertEqual(self.host.echoes, ["yes" if expected else "no"], condition)

    def test_while_break_continue(self):
        self.load(
            "alias w {\n"
            "  var %i = 0\n"
            "  while (%i < 10) {\n"
            "    inc %i\n"
            "    if (%i == 2) { continue }\n"
            "    if (%i == 4) { break }\n"
            "    echo %i\n"
            "  }\n"
            "}"
        )
        self.alias("w")
        self.assertEqual(self.host.echoes, ["1", "3"])

    def test_runaway_loop_is_stopped(self):
        self.load("alias forever while (1) { noop }\nalias noop return")
        self.alias("forever")
        self.assertEqual(len(self.host.reports), 1)
        self.assertRegex(self.host.reports[0], "too many times|too long")

    def test_iif(self):
        self.load("alias i echo $iif($1 > 5,big,small)")
        self.alias("i 9")
        self.alias("i 1")
        self.assertEqual(self.host.echoes, ["big", "small"])

    def test_iif_keeps_spaces_after_commas(self):
        # Recorded as it is today: the space after each comma is kept.
        self.load("alias i echo [$iif($1 > 5, big, small)]")
        self.alias("i 9")
        self.assertEqual(self.host.echoes, ["[ big]"])


class VariableTests(EngineTestCase):
    def test_global_variables_are_saved(self):
        self.load("alias count { inc %n | inc %n 5 | echo %n }")
        self.alias("count")
        self.assertEqual(self.host.echoes, ["6"])
        self.assertEqual(len(self.host.timers), 1)  # saving is put off for 2 seconds
        self.host.run_timers()
        with open(self.vars_path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"n": "6"})

    def test_saved_variables_are_loaded(self):
        with open(self.vars_path, "w", encoding="utf-8") as handle:
            json.dump({"greeting": "hiya"}, handle)
        engine = ScriptEngine(self.host, self.folder, self.vars_path)
        self.engine = engine
        self.load("alias g echo %greeting")
        self.alias("g")
        self.assertEqual(self.host.echoes, ["hiya"])

    def test_local_variables_are_not_saved(self):
        self.load("alias l { var %tmp = 1 | echo %tmp }")
        self.alias("l")
        self.assertEqual(self.engine.globals, {})

    def test_set_unset_dec(self):
        self.load("alias s { set %a 10 | dec %a 3 | echo %a | unset %a | echo [%a] }")
        self.alias("s")
        self.assertEqual(self.host.echoes, ["7", "[]"])

    def test_close_saves_pending_changes(self):
        self.load("alias s set %x 1")
        self.alias("s")
        self.engine.close()
        with open(self.vars_path, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"x": "1"})


class FunctionTests(EngineTestCase):
    def check(self, expression, expected):
        self.engine.scripts.clear()
        self.host.echoes.clear()
        self.host.reports.clear()
        self.load("alias f echo [" + expression + "]")
        self.alias("f")
        self.assertEqual(self.host.reports, [], expression)
        self.assertEqual(self.host.echoes, ["[" + expected + "]"], expression)

    def test_functions(self):
        cases = [
            ("$len(hello)", "5"),
            ("$left(hello,2)", "he"),
            ("$right(hello,3)", "llo"),
            ("$mid(hello,2,3)", "ell"),
            ("$upper(abc)", "ABC"),
            ("$lower(ABC)", "abc"),
            ("$replace(a-b-c,-,+)", "a+b+c"),
            ("$remove(a-b-c,-)", "abc"),
            ("$pos(banana,a,2)", "4"),
            ("$str(ab,3)", "ababab"),
            ("$calc((2+3)*4)", "20"),
            ("$calc(7/2)", "3.5"),
            ("$calc(2^10)", "1024"),
            ("$abs(-3)", "3"),
            ("$int(3.9)", "3"),
            ("$round(2.567,2)", "2.57"),
            ("$sqrt(16)", "4"),
            ("$chr(65)", "A"),
            ("$asc(A)", "65"),
            ("$strip(\x02bold\x02)", "bold"),
            ("$gettok(a b c,2,32)", "b"),
            ("$gettok(a b c,-1,32)", "c"),
            ("$gettok(a.b.c,2-,46)", "b.c"),
            ("$numtok(a b c,32)", "3"),
            ("$istok(a b c,B,32)", "1"),
            ("$me", "Apple"),
            ("$network", "Libera"),
            ("$server", "irc.libera.chat"),
            ("$active", "#test"),
        ]
        for expression, expected in cases:
            self.check(expression, expected)

    def test_unknown_identifier(self):
        self.load("alias u echo $nosuchthing")
        self.alias("u")
        self.assertIn("unknown identifier $nosuchthing", self.host.reports[0])

    def test_calc_is_safe(self):
        self.assertEqual(safe_calc("1 + 2"), "3")
        for bad in ("__import__('os')", "9 ^ 1000", "1/0", "abc", "1e308*10"):
            with self.assertRaises(ScriptError, msg=bad):
                safe_calc(bad)

    def test_wildcards(self):
        self.assertTrue(wild_match("*apple*", "I like Apple pie"))
        self.assertFalse(wild_match("*apple*", "I like Apple pie", case=True))
        self.assertTrue(wild_match("a?c", "abc"))
        self.assertFalse(wild_match("a?c", "abbc"))


class EventTests(EngineTestCase):
    def test_text_event_matches_wildcard_and_target(self):
        self.load("on *:TEXT:*apple*:#:{ speak $nick mentioned apple in $chan }")
        self.text_event("I like apples")
        self.text_event("no match here")
        self.text_event("apple in private", chan="")
        self.assertEqual(self.host.spoken, ["bob mentioned apple in #test"])

    def test_specific_channel_and_private_targets(self):
        self.load("on *:TEXT:*:#other:echo other\non *:TEXT:*:?:echo private")
        self.text_event("hi")
        self.text_event("hi", chan="#other")
        self.text_event("hi", chan="")
        self.assertEqual(self.host.echoes, ["other", "private"])

    def test_reply_goes_to_the_channel(self):
        self.load("on *:TEXT:!time:#:msg $chan the time")
        self.text_event("!time")
        self.assertEqual(self.host.sent, [("msg", "#test", "the time")])

    def test_halt_in_input_event(self):
        self.load("on *:INPUT:*:{ if ($1 == secret) { halt } }")
        self.assertTrue(self.engine.fire("INPUT", {"text": "secret stuff", "chan": "#test"}))
        self.assertFalse(self.engine.fire("INPUT", {"text": "hello", "chan": "#test"}))

    def test_start_event_runs_on_load(self):
        self.load("on *:START:echo started")
        self.assertEqual(self.host.echoes, ["started"])

    def test_join_event_with_me(self):
        self.load("on *:JOIN:#:{ if ($nick != $me) { echo $nick joined $chan } }")
        self.engine.fire("JOIN", {"nick": "Apple", "chan": "#test", "target": "#test", "text": ""})
        self.engine.fire("JOIN", {"nick": "bob", "chan": "#test", "target": "#test", "text": ""})
        self.assertEqual(self.host.echoes, ["bob joined #test"])

    def test_error_in_one_script_does_not_stop_the_next(self):
        self.load("on *:TEXT:*:#:frobnicate", name="a.mrc")
        self.load("on *:TEXT:*:#:echo still runs", name="b.mrc")
        self.text_event("hi")
        self.assertEqual(self.host.echoes, ["still runs"])
        self.assertEqual(len(self.host.reports), 1)

    def test_commands_go_to_the_host(self):
        self.load(
            "alias c {\n"
            "  join #new\n  part #old\n  nick Pear\n  kick bob bye now\n"
            "  mode +m\n  topic hello\n  raw PRIVMSG x :y\n  notice bob hi\n"
            "  me waves\n  describe #x dances\n  splay mention\n"
            "}"
        )
        self.alias("c")
        self.assertEqual(self.host.commands, ["/join #new", "/part #old", "/nick Pear"])
        self.assertEqual(
            self.host.raws,
            [
                "KICK #test bob :bye now",
                "MODE #test +m",
                "TOPIC #test :hello",
                "PRIVMSG x :y",
            ],
        )
        self.assertEqual(
            self.host.sent,
            [
                ("notice", "bob", "hi"),
                ("action", "#test", "waves"),
                ("action", "#x", "dances"),
            ],
        )
        self.assertEqual(self.host.played, ["mention"])


class SafetyTests(EngineTestCase):
    def test_chat_text_is_never_run(self):
        self.load("on *:TEXT:*:#:msg $chan you said: $1-")
        self.text_event("$me %secret $calc(1+1)")
        self.assertEqual(self.host.sent, [("msg", "#test", "you said: $me %secret $calc(1+1)")])

    def test_chat_text_in_a_timer_is_never_run(self):
        self.load("on *:TEXT:*:#:timer 1 5 msg $chan later: $1-")
        self.text_event("$me")
        self.host.run_timers()
        self.assertEqual(self.host.sent, [("msg", "#test", "later: $me")])

    def test_bold_and_colour_codes_are_kept(self):
        # Bug 3 in the audit: bold (\x02) and colour (\x03) codes in chat text
        # came out as % and $.
        self.load("on *:TEXT:*:#:msg $chan $1-")
        self.text_event("\x02bold\x02 \x0304red \x01x")
        self.assertEqual(self.host.sent, [("msg", "#test", "\x02bold\x02 \x0304red \x01x")])

    def test_colour_code_in_a_timer_is_never_run(self):
        # Bug 3 in the audit: a colour code (\x03) in chat text turned into $
        # inside a timer, so "\x03me" ran as $me when the timer fired.
        self.load("on *:TEXT:*:#:timer 1 5 msg $chan later: $1-")
        self.text_event("\x03me \x01me \x02secret")
        self.host.run_timers()
        self.assertEqual(self.host.sent, [("msg", "#test", "later: \x03me \x01me \x02secret")])

    def test_chat_text_after_a_later_sign_is_never_run(self):
        # "$!" followed by chat text must not join up with it into $me.
        self.load("on *:TEXT:*:#:timer 1 5 msg $chan x$!$1")
        self.text_event("me")
        self.host.run_timers()
        self.assertEqual(self.host.sent, [("msg", "#test", "x$me")])

    def test_codes_in_a_variable_are_kept(self):
        self.load("on *:TEXT:*:#:{\n  set %said $1-\n  msg $chan %said\n}")
        self.text_event("\x02hi\x02")
        self.assertEqual(self.host.sent, [("msg", "#test", "\x02hi\x02")])
        self.assertEqual(self.engine.globals["said"], "\x02hi\x02")

    def test_only_listed_functions_and_commands_exist(self):
        self.assertTrue(all(callable(fn) for fn in FUNCTIONS.values()))
        self.assertIn("len", FUNCTIONS)
        table = self.engine.commands.table
        self.assertIn("msg", table)
        self.assertIn("quote", table)
        self.assertNotIn("timer", table)
        self.load("alias t __init__ x")
        self.alias("t")
        self.assertIn("unknown command", self.host.reports[-1])


class TimerTests(EngineTestCase):
    def test_repeats_then_stops(self):
        self.load("alias t timerx 3 2 echo tick")
        self.alias("t")
        for _ in range(5):
            self.host.run_timers()
        self.assertEqual(self.host.echoes, ["tick", "tick", "tick"])
        self.assertEqual(self.engine.timers, {})

    def test_shortest_interval_is_half_a_second(self):
        self.load("alias t timer 1 0 echo tick")
        self.alias("t")
        self.assertEqual(self.host.timers[0].seconds, 0.5)

    def test_evaluate_later(self):
        self.load("alias t timer 1 1 echo $!me")
        self.alias("t")
        self.host.nick = "Pear"
        self.host.run_timers()
        self.assertEqual(self.host.echoes, ["Pear"])

    def test_evaluate_later_with_brackets(self):
        # The whole identifier is worked out when the timer fires, brackets and all.
        self.load("alias t {\n  set %x abc\n  timer 1 1 echo $!len(%x) now $len(%x)\n}")
        self.alias("t")
        self.engine.globals["x"] = "abcdef"
        self.host.run_timers()
        self.assertEqual(self.host.echoes, ["6 now 3"])

    def test_later_sign_outside_a_timer_is_just_a_dollar(self):
        self.load("alias t echo $!me costs $!5")
        self.alias("t")
        self.assertEqual(self.host.echoes, ["$me costs $5"])

    def test_a_timer_can_start_a_timer(self):
        self.load("alias t timer 1 1 timer 1 1 echo $!me")
        self.alias("t")
        self.host.run_timers()  # the first timer sets up the second
        self.host.nick = "Pear"
        self.host.run_timers()
        self.assertEqual(self.host.echoes, ["Apple"])  # filled in when the first one fired

    def test_timer_off(self):
        self.load("alias t timerx 0 1 echo tick\nalias s timerx off")
        self.alias("t")
        self.alias("s")
        self.host.run_timers()
        self.assertEqual(self.host.echoes, [])

    def test_too_many_timers(self):
        self.load("alias t timer 1 60 echo x")
        for _ in range(21):
            self.alias("t")
        self.assertEqual(len(self.engine.timers), 20)
        self.assertEqual(self.host.reports, ["Script error in test.mrc line 1: too many timers are running"])


if __name__ == "__main__":
    unittest.main()
