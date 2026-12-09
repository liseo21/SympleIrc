"""Releases 3.69 to 3.71: the busiest channels (/busiest), who you are
(/whoami) and someone's other nicknames (/nicks), in busiest_whoami_nicks.py."""

import time
from unittest import mock

import support  # noqa: F401  (a throwaway settings folder)

from test_window import WindowTestCase, settle


class BusiestTests(WindowTestCase):
    def test_busiest(self):
        self.frame.commands.handle("/busiest")
        self.assertEqual(
            self.speaker.spoken[-1], "No one has spoken in your channels in the last 10 minutes."
        )
        conn = self.sign_in()
        conn.handle_line(":Apple!u@h JOIN #other")
        for line in (
            ":carol!u@h PRIVMSG #other :a",
            ":carol!u@h PRIVMSG #other :b",
            ":dave!u@h PRIVMSG #other :c",
        ):
            conn.handle_line(line)
        settle()
        self.frame.commands.handle("/busiest")
        self.assertEqual(
            self.speaker.spoken[-1], "Busiest in the last 10 minutes: #other on Local 4, #test on Local 1."
        )
        later = time.time() + 3600
        with mock.patch("simple_irc.ui.busiest_whoami_nicks.time.time", return_value=later):
            self.frame.commands.handle("/busiest")
        self.assertIn("No one has spoken", self.speaker.spoken[-1])
        self.frame.commands.handle("/busiest soon")
        self.assertIn("10m, 1h30m or 90s", self.speaker.spoken[-1])


class WhoamiTests(WindowTestCase):
    def test_whoami(self):
        self.frame.commands.handle("/whoami")
        self.assertIn("You are not connected to Local", self.speaker.spoken[-1])
        conn = self.sign_in()
        self.frame.commands.handle("/whoami")
        self.assertEqual(self.speaker.spoken[-1], "You are Apple on Local, in 1 channel: #test.")
        conn.marked_away, conn.away_reason = True, "lunch"
        conn.handle_line(":Apple!u@h JOIN #other")
        settle()
        self.frame.commands.handle("/whoami")
        self.assertEqual(
            self.speaker.spoken[-1],
            "You are Apple on Local, marked away: lunch, in 2 channels: #test, #other.",
        )


class NicksTests(WindowTestCase):
    def test_nicks(self):
        conn = self.sign_in()
        self.frame.commands.handle("/nicks bob")
        self.assertEqual(
            self.speaker.spoken[-1], "You have not seen bob change nickname since the program started."
        )
        for line in (":bob!u@h NICK :bob_away", ":bob_away!u@h NICK :bobby", ":bobby!u@h NICK :BOB"):
            conn.handle_line(line)
        settle()
        for name in ("bob", "bobby", "@BOB"):
            self.frame.commands.handle(f"/nicks {name}")
            self.assertEqual(
                self.speaker.spoken[-1], "Nicknames: bob, then bob_away, then bobby, then BOB.", name
            )
        self.frame.commands.handle("/nicks")
        self.assertIn("Usage: /nicks", self.speaker.spoken[-1])
