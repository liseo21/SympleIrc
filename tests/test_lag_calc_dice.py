"""Releases 3.57 to 3.59: /lag, /calc, /roll and /pick (lag_calc_dice.py)."""

import unittest
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui.lag_calc_dice import LAG_TOKEN, shown, work_out
from test_window import WindowTestCase, settle


class LagTests(WindowTestCase):
    def test_lag(self):
        self.frame.commands.handle("/lag")
        self.assertEqual(self.speaker.spoken[-1], "Connect to a server first.")
        conn = self.sign_in()
        self.frame.commands.handle("/lag")
        self.assertEqual(self.speaker.spoken[-1], "Asking the server...")
        token = conn.sent[-1].removeprefix("PING :")
        self.assertTrue(token.startswith(LAG_TOKEN))
        conn.handle_line(":srv PONG srv :not-ours")
        settle()
        self.assertEqual(self.speaker.spoken[-1], "Asking the server...")
        conn.handle_line(f":srv PONG srv :{token}")
        settle()
        said = self.speaker.spoken[-1]
        self.assertTrue(said.endswith(" seconds.") and "The server answered in " in said, said)
        self.assertIn("milliseconds. Connected for ", said)
        conn.handle_line(f":srv PONG srv :{token}")  # a second answer is not said again
        settle()
        self.assertEqual(self.speaker.spoken[-1], said)
        self.assertIsNone(conn.lag_asked)


class CalcTests(unittest.TestCase):
    def test_sums(self):
        for text, answer in (
            ("12*7+3", "87"),
            ("12 x 7", "84"),
            ("2^10", "1024"),
            ("(1+2)*3", "9"),
            ("10/4", "2.5"),
            ("-3 + 1", "-2"),
            ("1/3", "0.3333333333"),
            ("6÷2×3", "9"),
            ("7 % 3", "1"),
        ):
            self.assertEqual(shown(work_out(text)), answer, text)

    def test_refused(self):
        for text in (
            "",
            "2**1000",
            "abc",
            "__import__('os')",
            "1+",
            "True+1",
            "9**9**9",
            "x" * 300,
            "1e300*1e300",
        ):
            with self.assertRaises((ValueError, OverflowError), msg=text):
                work_out(text)
        with self.assertRaises(ZeroDivisionError):
            work_out("1/0")


class CalcWindowTests(WindowTestCase):
    def test_typed(self):
        self.frame.commands.handle("/calc 12*7+3")
        self.assertEqual(self.speaker.spoken[-1], "87")
        self.frame.commands.handle("/calc 1/0")
        self.assertEqual(self.speaker.spoken[-1], "That divides by zero.")
        self.frame.commands.handle("/calc hello")
        self.assertIn("not a sum", self.speaker.spoken[-1])
        self.frame.commands.handle("/calc send 2^10")
        self.assertEqual(self.frame.input_box.GetValue(), "2^10 = 1024")
        self.frame.commands.handle("/calc")
        self.assertIn("Usage: /calc", self.speaker.spoken[-1])


class DiceTests(WindowTestCase):
    def test_roll(self):
        with mock.patch("simple_irc.ui.lag_calc_dice.random.randint", side_effect=[4, 3, 5, 6]):
            self.frame.commands.handle("/roll")
            self.assertEqual(self.speaker.spoken[-1], "1d6: 4.")
            self.frame.commands.handle("/roll 2d6+1")
            self.assertEqual(self.speaker.spoken[-1], "2d6+1: 3 and 5, plus 1, total 9.")
            conn = self.sign_in()
            self.frame.commands.handle("/roll send d20")
            self.assertEqual(conn.sent[-1], "PRIVMSG #test :rolled 1d20: 6")
        self.frame.commands.handle("/roll 50d6")
        self.assertIn("Usage: /roll", self.speaker.spoken[-1])

    def test_pick(self):
        with mock.patch("simple_irc.ui.lag_calc_dice.random.choice", side_effect=lambda c: c[1]):
            self.frame.commands.handle("/pick pizza, pasta or salad")
            self.assertEqual(self.speaker.spoken[-1], "I pick pasta.")
            conn = self.sign_in()
            self.frame.commands.handle("/pick send tea or coffee")
            self.assertEqual(conn.sent[-1], "PRIVMSG #test :picked coffee, from tea, coffee")
        self.frame.commands.handle("/pick pizza")
        self.assertIn("Usage: /pick", self.speaker.spoken[-1])
