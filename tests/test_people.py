"""The people list beside the messages (people_support.py), in the real
window, built hidden."""

import unittest
from dataclasses import replace
from unittest import mock

import wx

from test_window import WindowTestCase, alt_key, check_labels, settle


class OffTests(WindowTestCase):
    def test_off_by_default(self):
        from simple_irc.settings.settings_store import DEFAULT_SETTINGS

        self.assertFalse(DEFAULT_SETTINGS.people_list)
        self.sign_in()
        self.assertFalse(self.frame.people_list.IsShown())


class PeopleTestCase(WindowTestCase):
    settings_changes = {"people_list": True}

    def people(self):
        listbox = self.frame.people_list
        return [listbox.GetString(i) for i in range(listbox.GetCount())]

    def choose(self, spoken):
        self.frame.people_list.SetSelection(self.people().index(spoken))


class PeopleTests(PeopleTestCase):
    def test_who_is_in_the_channel(self):
        self.sign_in()
        self.assertTrue(self.frame.people_list.IsShown())
        self.assertEqual(self.people(), ["bob, operator", "carol, voice", "Apple"])
        self.assertEqual(self.frame.people_label.GetLabel(), "&People in #test, 3 people")

    def test_it_keeps_up(self):
        conn = self.sign_in()
        conn.handle_line(":dave!u@h JOIN #test")
        conn.handle_line(":carol!u@h PART #test")
        conn.handle_line(":Apple!u@h MODE #test +v dave")
        self.frame.people.refresh()
        self.assertEqual(self.people(), ["bob, operator", "dave, voice", "Apple"])

    def test_it_stays_still_while_you_read_it(self):
        conn = self.sign_in()
        self.choose("carol, voice")
        conn.handle_line(":aaron!u@h JOIN #test")
        with mock.patch.object(wx.Window, "FindFocus", return_value=self.frame.people_list):
            self.frame.people.refresh()
            self.assertNotIn("aaron", self.people())
        self.frame.people.refresh()
        self.assertIn("aaron", self.people())
        self.assertEqual(self.frame.people.chosen(), "carol", "you were moved off the person you were on")

    def test_enter_puts_the_name_in_the_typing_box(self):
        self.sign_in()
        self.choose("bob, operator")
        key = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        key.SetKeyCode(wx.WXK_RETURN)
        key.SetEventObject(self.frame.people_list)
        self.frame.people_list.GetEventHandler().ProcessEvent(key)
        self.assertEqual(self.frame.input_box.GetValue(), "bob: ")

    def test_enter_can_talk_privately_instead(self):
        conn = self.sign_in()
        self.frame.settings = replace(self.frame.settings, people_enter_query=True)
        self.choose("carol, voice")
        key = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        key.SetKeyCode(wx.WXK_RETURN)
        key.SetEventObject(self.frame.people_list)
        self.frame.people_list.GetEventHandler().ProcessEvent(key)
        settle()
        self.assertEqual(conn.channel, "carol")
        self.assertEqual(self.frame.input_box.GetValue(), "", "the name is not typed")

    def test_enter_shows_their_window(self):
        # With separate windows on, Enter (when chosen) opens the conversation's window.
        conn = self.sign_in()
        self.frame.settings = replace(self.frame.settings, people_enter_query=True, buffers=True)
        self.frame.buffers.apply_setting()
        self.frame.commands.handle("/window #test")
        settle()
        self.choose("carol, voice")
        key = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        key.SetKeyCode(wx.WXK_RETURN)
        key.SetEventObject(self.frame.people_list)
        self.frame.people_list.GetEventHandler().ProcessEvent(key)
        settle()
        self.assertEqual(conn.channel, "carol")
        self.assertEqual(self.frame.buffers.shown, (conn.profile.id, "carol"))

    def test_the_menu_does_what_it_says(self):
        conn = self.sign_in()
        self.choose("carol, voice")
        people = self.frame.people
        expected = {
            "&Who is this?": "WHOIS carol",
            "Make an &operator (+o)": "MODE #test +o carol",
            "&Remove operator (-o)": "MODE #test -o carol",
            "Give &voice (+v)": "MODE #test +v carol",
            "Take voice &away (-v)": "MODE #test -v carol",
            "&Kick from the channel": "KICK #test carol",
        }
        for item_id, (label, _) in zip(people.action_ids, people.actions, strict=True):
            with self.subTest(label):
                self.frame.commands.handle("/channel #test")  # Talk privately takes you to carol
                settle()
                self.choose("carol, voice")
                conn.sent.clear()
                self.assertTrue(self.frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, item_id)))
                settle()
                if label in expected:
                    self.assertEqual(conn.sent, [expected[label]])
        self.assertIn("carol", conn.queries)  # Talk privately
        self.assertIn("carol", self.frame.input_box.GetValue())  # Insert name

    def test_the_menu_itself(self):
        self.sign_in()
        menu = self.frame.people.menu()
        labels = [item.GetItemLabel() for item in menu.GetMenuItems() if not item.IsSeparator()]
        menu.Destroy()
        self.assertEqual(len(labels), 13)
        self.assertIn("&Talk privately\tCtrl+Q", labels)  # the menu tells you the hotkeys
        self.assertIn("Send a private &message\tCtrl+P", labels)
        keys = [alt_key(label) for label in labels]
        self.assertNotIn(None, keys)
        self.assertEqual(len(keys), len(set(keys)), "two menu items share a key")
        with mock.patch.object(self.frame, "PopupMenu") as popup:
            self.frame.people.on_menu(wx.ContextMenuEvent())
            popup.assert_not_called()  # nobody chosen yet
            self.choose("bob, operator")
            self.frame.people.on_menu(wx.ContextMenuEvent())
            popup.assert_called_once()

    def press(self, letter, control=True, shift=False):
        key = wx.KeyEvent(wx.wxEVT_KEY_DOWN)
        key.SetKeyCode(ord(letter))
        key.SetControlDown(control)
        key.SetShiftDown(shift)
        key.SetEventObject(self.frame.people_list)
        self.frame.people_list.GetEventHandler().ProcessEvent(key)
        settle()

    def test_control_q_talks_privately(self):
        conn = self.sign_in()
        self.choose("carol, voice")
        self.press("Q")
        self.assertEqual(conn.channel, "carol")
        self.assertIn("carol", conn.queries)

    def test_double_click_talks_privately(self):
        conn = self.sign_in()
        self.choose("carol, voice")
        listbox = self.frame.people_list
        click = wx.CommandEvent(wx.wxEVT_LISTBOX_DCLICK, listbox.GetId())
        click.SetEventObject(listbox)
        listbox.GetEventHandler().ProcessEvent(click)
        settle()
        self.assertEqual(conn.channel, "carol")
        self.assertIn("carol", conn.queries)

    def test_control_p_starts_a_private_message(self):
        conn = self.sign_in()
        self.choose("bob, operator")
        self.press("P")
        box = self.frame.input_box
        self.assertEqual(box.GetValue(), "/msg bob ")
        self.assertEqual(box.GetInsertionPoint(), len("/msg bob "))
        self.assertEqual(conn.channel, "#test", "a private message should not move you")
        box.AppendText("are you there?")
        self.frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]
        settle()
        self.assertIn("PRIVMSG bob :are you there?", conn.sent)
        self.assertEqual(conn.channel, "#test")

    def test_what_was_typed_becomes_the_message(self):
        self.sign_in()
        self.frame.input_box.SetValue("hello there ")
        self.choose("bob, operator")
        self.press("P")
        self.assertEqual(self.frame.input_box.GetValue(), "/msg bob hello there")

    def test_other_keys_are_left_alone(self):
        conn = self.sign_in()
        self.choose("carol, voice")
        self.press("Q", control=False)  # plain letters jump to a name, as in any list
        self.press("Q", shift=True)
        self.assertEqual(conn.channel, "#test")
        self.assertEqual(self.frame.input_box.GetValue(), "")

    def test_the_names_window_can_send_a_private_message(self):
        conn = self.sign_in()
        frame = self.frame

        def answer(dialog):
            self.shown.append(type(dialog).__name__)
            dialog.name_list.SetSelection(1)  # carol
            from test_window import press

            press(dialog.message_button)
            return getattr(dialog, "ended", wx.ID_CANCEL)

        with mock.patch.object(self, "show_modal", answer):
            frame.places.show_names()
        self.assertIn("NamesDialog", self.shown)
        self.assertEqual(frame.input_box.GetValue(), "/msg carol ")
        self.assertEqual(conn.channel, "#test")

    def test_nobody_chosen(self):
        self.sign_in()
        self.frame.people.act(self.frame.people.actions[1][1])
        settle()
        self.assertIn("Choose someone in the people list first.", self.lines()[-1])

    def test_not_in_a_channel(self):
        self.sign_in()
        self.frame.commands.handle("/query carol")
        settle()
        self.assertEqual(self.people(), [])
        self.assertEqual(self.frame.people_label.GetLabel(), "&People: not in a channel")
        self.frame.commands.handle("/channel #test")
        settle()
        self.assertEqual(len(self.people()), 3)

    def test_switching_it_off(self):
        self.sign_in()
        from dataclasses import replace

        self.frame.settings = replace(self.frame.settings, people_list=False)
        self.frame.people.apply_setting()
        self.assertFalse(self.frame.people_list.IsShown())
        self.assertFalse(self.frame.people.timer.IsRunning())

    def test_labels_with_the_list_shown(self):
        self.sign_in()
        check_labels(self, self.frame, extra_keys=[alt_key(self.frame.GetMenuBar().GetMenuLabel(0))])


class WithWindowsTests(PeopleTestCase):
    settings_changes = {"people_list": True, "buffers": True}

    def test_each_channel_window_shows_its_own_people(self):
        conn = self.sign_in()
        for line in (
            ":Apple!u@h JOIN #two",
            ":srv 353 Apple = #two :Apple zed",
            ":srv 366 Apple #two :End",
        ):
            conn.handle_line(line)
        settle()
        self.frame.commands.handle("/window #two")
        settle()
        self.assertEqual(self.people(), ["Apple", "zed"])
        self.frame.commands.handle("/window #test")
        settle()
        self.assertEqual(self.people(), ["bob, operator", "carol, voice", "Apple"])
        self.frame.commands.handle("/window Local status")
        settle()
        self.assertEqual(self.people(), [])


if __name__ == "__main__":
    unittest.main()
