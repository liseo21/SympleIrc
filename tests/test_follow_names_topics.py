"""Releases 4.25 to 4.27: one person's messages (Alt+Shift+Up and Down, /follow), a
name said only once in a row (the name_once setting), and /topics."""

from dataclasses import replace
from unittest import mock

import wx

import support  # noqa: F401  (a throwaway settings folder)

from simple_irc.ui import where_pins
from test_window import WindowTestCase, settle


class FollowTests(WindowTestCase):
    def talk(self, conn):
        for line in (
            ":bob!u@h PRIVMSG #test :one from bob",
            ":carol!u@h PRIVMSG #test :one from carol",
            ":BOB!u@h PRIVMSG #test :two from bob",
            ":carol!u@h PRIVMSG #test :two from carol",
        ):
            conn.handle_line(line)
        settle()

    def test_steps_through_one_person(self):
        conn = self.sign_in()
        self.talk(conn)
        say = lambda: self.speaker.spoken[-1]  # noqa: E731
        self.frame.commands.handle("/follow")  # from the newest: carol's
        self.assertEqual(say(), "Local, carol: two from carol")
        self.frame.commands.handle("/follow")
        self.assertEqual(say(), "Local, carol: one from carol")
        self.frame.commands.handle("/follow")
        self.assertEqual(say(), "No earlier message from carol.")
        self.frame.commands.handle("/follow next")
        self.assertEqual(say(), "Local, carol: two from carol")
        self.frame.commands.handle("/follow next")
        self.assertEqual(say(), "No later message from carol.")
        # Alt+Shift+Left moves to bob's line; then Up follows bob, whatever the case.
        self.frame.review.step("chat", -1)
        self.assertEqual(say(), "Local, BOB: two from bob")
        self.frame.commands.handle("/follow")
        self.assertEqual(say(), "Local, bob: one from bob")
        self.frame.commands.handle("/follow sideways")
        self.assertIn("Usage: /follow", say())

    def test_the_keys(self):
        conn = self.sign_in()
        self.talk(conn)
        review = self.frame.review

        def press(code):
            event = mock.Mock()
            event.GetKeyCode.return_value = code
            event.ControlDown.return_value = False
            event.AltDown.return_value = True
            event.ShiftDown.return_value = True
            review.on_key(event)

        press(wx.WXK_UP)
        self.assertEqual(self.speaker.spoken[-1], "Local, carol: two from carol")
        press(wx.WXK_UP)
        self.assertEqual(self.speaker.spoken[-1], "Local, carol: one from carol")
        press(wx.WXK_DOWN)
        self.assertEqual(self.speaker.spoken[-1], "Local, carol: two from carol")

    def test_nothing_yet(self):
        self.frame.commands.handle("/follow")
        self.assertEqual(self.speaker.spoken[-1], "Nothing here yet.")


class NameOnceTests(WindowTestCase):
    def heard(self, conn, *lines):
        before = len(self.speaker.spoken)
        for line in lines:
            conn.handle_line(line)
        settle()
        return self.speaker.spoken[before:]

    def test_off_at_first(self):
        conn = self.sign_in()
        self.assertFalse(self.frame.settings.name_once)
        said = self.heard(conn, ":bob!u@h PRIVMSG #test :a", ":bob!u@h PRIVMSG #test :b")
        self.assertEqual(said, ["Local, bob: a", "Local, bob: b"])

    def test_on(self):
        conn = self.sign_in()
        self.frame.settings = replace(self.frame.settings, name_once=True)
        said = self.heard(
            conn,
            ":carol!u@h PRIVMSG #test :hi",
            ":carol!u@h PRIVMSG #test :how are you",
            ":Carol!u@h PRIVMSG #test :still me",
            ":bob!u@h PRIVMSG #test :hello",
            ":carol!u@h PRIVMSG #test :back",
            ":carol!u@h PRIVMSG #test :\x01ACTION waves\x01",
        )
        self.assertEqual(
            said,
            [
                "Local, carol: hi",
                "Local, how are you",
                "Local, still me",
                "Local, bob: hello",
                "Local, carol: back",
                "Local, * carol waves",
            ],
        )
        # The messages themselves keep the name; only what is spoken leaves it out.
        self.assertTrue(any(line.endswith("Local, carol: how are you") for line in self.lines()))

    def test_anything_else_brings_the_name_back(self):
        conn = self.sign_in()
        self.frame.settings = replace(self.frame.settings, name_once=True)
        said = self.heard(
            conn,
            ":carol!u@h PRIVMSG #test :hi",
            ":dave!u@h JOIN #test",
            ":carol!u@h PRIVMSG #test :welcome dave",
        )
        self.assertEqual(said[0], "Local, carol: hi")
        self.assertEqual(said[-1], "Local, carol: welcome dave")

    def test_check_box_on_the_speech_tab(self):
        from simple_irc.ui.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self.frame, self.frame.settings)
        try:
            self.assertFalse(dialog.name_once_box.GetValue())
            dialog.name_once_box.SetValue(True)
            self.assertTrue(dialog.get_settings().name_once)
        finally:
            dialog.Destroy()


class TopicsTests(WindowTestCase):
    def test_none_yet(self):
        self.sign_in()
        self.frame.commands.handle("/topics")
        self.assertEqual(self.speaker.spoken[-1], "The topic of #test has not changed since you joined.")

    def test_choices(self):
        kept = [(0.0, "", "Old"), (1000.0, "bob", "Newer"), (1100.0, "carol", "")]
        self.assertEqual(
            where_pins.topic_choices(kept, 1160.0),
            [
                "carol, 1 minute ago: (no topic)",
                "bob, 2 minutes and 40 seconds ago: Newer",
                "When you joined: Old",
            ],
        )

    def test_list_and_copy(self):
        conn = self.sign_in()
        conn.handle_line(":srv 332 Apple #test :First topic")
        conn.handle_line(":bob!u@h TOPIC #test :Second topic")
        conn.handle_line(":carol!u@h TOPIC #test :Third topic")
        settle()
        seen = []

        def pick_second(dialog):
            if isinstance(dialog, wx.SingleChoiceDialog):
                seen.append("shown")
                dialog.SetSelection(1)
                return wx.ID_OK
            return wx.ID_CANCEL

        with mock.patch.object(self, "show_modal", side_effect=pick_second):
            self.frame.commands.handle("/topics")
        self.assertEqual(seen, ["shown"])
        self.assertEqual(self.copied[-1], "Second topic")
        self.assertEqual(self.speaker.spoken[-1], "Copied the topic.")
        kept = conn.topic_history["#test"]
        self.assertEqual([t for _, _, t in kept], ["First topic", "Second topic", "Third topic"])
