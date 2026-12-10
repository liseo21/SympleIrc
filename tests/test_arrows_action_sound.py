"""Release 3.75: stepping through chat moved to Alt+Shift+Left and Right, so
Control+Left and Right jump by word again; and a sound for /me actions."""

import unittest

import support  # noqa: F401  (a throwaway settings folder)
from support import FakeFrame, make_connection, registered

from simple_irc.settings.sound_choices import EVENT_WORDS, EVENTS, FALLBACK, SPOKEN
from simple_irc.ui import sounds
from test_window import WindowTestCase, settle


class ActionSoundTests(unittest.TestCase):
    def test_an_action_asks_for_the_action_sound_first(self):
        conn = make_connection(FakeFrame())
        registered(conn)
        conn.handle_line(":bob!u@h PRIVMSG #test :\x01ACTION waves\x01")
        self.assertEqual(conn.frame.messages[-1].sound, "action|message")
        conn.handle_line(":bob!u@h PRIVMSG #test :plain words")
        self.assertEqual(conn.frame.messages[-1].sound, "message")
        conn.handle_line(f":bob!u@h PRIVMSG #test :\x01ACTION waves at {conn.nick}\x01")
        self.assertEqual(conn.frame.messages[-1].sound, "mention", "a mention keeps its own sound")
        conn.handle_line(f":bob!u@h PRIVMSG {conn.nick} :\x01ACTION waves\x01")
        self.assertEqual(conn.frame.messages[-1].sound, "private", "and a private message")

    def test_the_event(self):
        self.assertIn("action", EVENTS)
        self.assertEqual(FALLBACK["action"], "", "nothing of its own until you choose it")
        self.assertIn("/me", SPOKEN["action"])
        self.assertEqual(EVENT_WORDS["me"], "action")
        self.assertIn("action", sounds.SOUND_NOTES)


class ActionSoundWindowTests(WindowTestCase):
    def test_chosen_on_its_own(self):
        self.frame.commands.handle("/sound me standard")
        settle()
        self.assertIn(("action", "standard"), self.frame.settings.event_sounds)
