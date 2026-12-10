"""Fixes from looking over releases 3.72 to 3.97 again."""

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui import speech
from test_window import WindowTestCase, settle


class AuditTests(WindowTestCase):
    def test_rejoin_keeps_the_password(self):
        conn = self.sign_in()
        conn.channel_keys["#test"] = "secret"
        conn.sent.clear()
        self.frame.commands.handle("/rejoin")
        self.assertEqual(conn.sent[-1], "JOIN #test secret")
        self.assertEqual(conn.pending_switch, "#test")

    def test_created_hides_the_modes_only_once(self):
        conn = self.sign_in()
        self.frame.commands.handle("/created")
        conn.handle_line(f":irc.test 324 {conn.nick} #test +nt")  # and this server sends no 329
        settle()
        self.assertFalse(any("Modes for" in line for line in self.lines()))
        conn.handle_line(f":irc.test 324 {conn.nick} #test +nt")  # your own /mode later
        settle()
        self.assertTrue(any("Modes for #test" in line for line in self.lines()), "shown as usual")

    def test_waitfor_follows_a_new_nickname(self):
        conn = self.sign_in()
        self.frame.commands.handle("/waitfor bob")
        conn.handle_line(":bob!u@h NICK bobby")
        conn.handle_line(":bobby!u@h PRIVMSG #test :back")
        settle()
        self.assertTrue(any("bobby has spoken" in line for line in self.lines()))

    def test_readall_clears_the_window_counts(self):
        self.sign_in()
        buffers = self.frame.buffers
        for buffer in buffers.others.values():
            buffer.new = 3
        self.frame.commands.handle("/readall")
        self.assertTrue(all(b.new == 0 and b.mentions == 0 for b in buffers.others.values()))

    def test_say_with_keeps_its_description(self):
        self.assertIn("voice of its own", speech.say_with.__doc__ or "")
