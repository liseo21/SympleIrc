"""The flood guard's counting (send_pacer.py), with a pretend clock."""

import unittest

import support  # noqa: F401 - sets up the path and a test settings folder

from simple_irc.network.send_pacer import SendPacer, is_urgent


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class SendPacerTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pacer = SendPacer(burst=5, gap=2.0, clock=self.clock)

    def test_a_burst_then_one_line_every_gap(self):
        self.assertEqual([self.pacer.take() for _ in range(6)], [True] * 5 + [False])
        self.assertAlmostEqual(self.pacer.wait_time(), 2.0)
        self.clock.now += 1.0
        self.assertFalse(self.pacer.take())
        self.assertAlmostEqual(self.pacer.wait_time(), 1.0)
        self.clock.now += 1.0
        self.assertTrue(self.pacer.take())
        self.assertFalse(self.pacer.take())

    def test_a_quiet_spell_fills_it_up_but_no_further(self):
        for _ in range(5):
            self.pacer.take()
        self.clock.now += 1000
        self.assertEqual([self.pacer.take() for _ in range(6)], [True] * 5 + [False])

    def test_no_wait_while_there_are_tokens(self):
        self.assertEqual(self.pacer.wait_time(), 0.0)

    def test_urgent_lines(self):
        for line in ("PONG :x", "pong :x", "PING :keepalive", "QUIT :Goodbye"):
            self.assertTrue(is_urgent(line), line)
        for line in ("PRIVMSG #a :PONG", "NOTICE bob :QUIT", "JOIN #a", ""):
            self.assertFalse(is_urgent(line), line)


if __name__ == "__main__":
    unittest.main()
