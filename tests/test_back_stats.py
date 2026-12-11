"""Release 4.91: coming back can say why and how long you were away (back_stats, off at
first), and the back wording can use {reason} and {time}."""

from dataclasses import replace
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.network.connection_commands import away_time
from test_window import WindowTestCase

CLOCK = "simple_irc.network.connection_commands.time.monotonic"


class BackStatsTests(WindowTestCase):
    def setUp(self):
        super().setUp()
        self.conn = self.sign_in()
        self.conn.sent.clear()

    def actions(self):
        return [line.split("ACTION ", 1)[1].rstrip("\x01") for line in self.conn.sent if "\x01ACTION" in line]

    def away_then_back(self, minutes):
        with mock.patch(CLOCK, return_value=1000.0):
            self.frame.commands.handle("/away sleeping")
        with mock.patch(CLOCK, return_value=1000.0 + minutes * 60):
            self.frame.commands.handle("/away")

    def test_away_time(self):
        self.assertEqual(away_time(30), "less than a minute")
        self.assertEqual(away_time(60), "1 minute")
        self.assertEqual(away_time(135 * 60 + 20), "2 hours and 15 minutes")
        self.assertEqual(away_time(3600), "1 hour")

    def test_off_at_first(self):
        self.frame.settings = replace(self.frame.settings, away_announce=True)
        self.away_then_back(135)
        self.assertEqual(self.actions(), ["is now away: sleeping", "is back"])

    def test_back_stats(self):
        self.frame.settings = replace(self.frame.settings, away_announce=True, back_stats=True)
        self.away_then_back(135)
        self.assertEqual(self.actions()[-1], "is back, has been sleeping for 2 hours and 15 minutes")

    def test_own_wording(self):
        self.frame.settings = replace(
            self.frame.settings, away_announce=True, back_said="returns after {time}"
        )
        self.away_then_back(5)
        self.assertEqual(self.actions()[-1], "returns after 5 minutes")

    def test_away_again_keeps_the_start(self):
        """A new reason while still away does not restart the time."""
        self.frame.settings = replace(self.frame.settings, away_announce=True, back_stats=True)
        with mock.patch(CLOCK, return_value=1000.0):
            self.frame.commands.handle("/away eating")
        with mock.patch(CLOCK, return_value=1600.0):
            self.frame.commands.handle("/away sleeping")
        with mock.patch(CLOCK, return_value=1000.0 + 3600):
            self.frame.commands.handle("/away")
        self.assertEqual(self.actions()[-1], "is back, has been sleeping for 1 hour")
