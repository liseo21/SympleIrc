"""Releases 3.15 to 3.18: registering the server's own way (account_registration.py),
/setname, people signing in and out and invites to others, and profiles
(profiles.py). Every one is off at first."""

import unittest
from dataclasses import replace
from unittest import mock

import wx

from support import FakeFrame, make_connection, registered

from simple_irc.network import account_registration
from simple_irc.network.profiles import KEYS, describe
from simple_irc.settings.key_bindings import DEFAULT_KEYS, refused
from simple_irc.settings.settings_store import DEFAULT_SETTINGS
from simple_irc.ui.register_dialog import RegisterDialog
from test_window import WindowTestCase, settle

PROFILE_CAP = "draft/metadata-2"


def connected(**settings):
    conn = make_connection(FakeFrame(**settings))
    registered(conn, ("#test", "#other"))
    conn.channel = "#test"
    conn.handle_line(":srv 353 Apple = #test :Apple bob ann")
    conn.handle_line(":srv 366 Apple #test :End")
    conn.frame.messages.clear()
    return conn


def said(conn):
    return [m.text for m in conn.frame.messages]


class OffAtFirstTests(unittest.TestCase):
    def test_every_new_setting_is_off(self):
        for name in ("account_registration", "real_names", "profiles", "account_notices", "invite_notices"):
            self.assertFalse(getattr(DEFAULT_SETTINGS, name), name)

    def test_asked_for_only_when_on(self):
        offered = f"batch setname account-notify invite-notify {PROFILE_CAP} draft/account-registration"
        conn = make_connection(FakeFrame())
        conn.caps.start()
        conn.handle_line(f":srv CAP * LS :{offered}")
        self.assertEqual(conn.sent[-1], "CAP REQ :batch")
        on = {"real_names": True, "account_notices": True, "invite_notices": True, "profiles": True}
        conn = make_connection(FakeFrame(**on))
        conn.caps.start()
        conn.handle_line(f":srv CAP * LS :{offered}")
        self.assertEqual(conn.sent[-1], f"CAP REQ :batch setname account-notify invite-notify {PROFILE_CAP}")

    def test_switched_on_while_connected(self):
        conn = connected(real_names=True, profiles=True)
        conn.caps.offered = {"setname": "", PROFILE_CAP: ""}
        conn.caps.apply_settings()
        self.assertEqual(conn.sent[-2:], ["CAP REQ :setname", f"CAP REQ :{PROFILE_CAP}"])
        conn.handle_line(f":srv CAP Apple ACK :{PROFILE_CAP}")
        self.assertEqual(conn.sent[-1], "METADATA * SUB " + " ".join(KEYS))


# ---- 3.15: registering the server's own way --------------------------------------------


class RegistrationTests(unittest.TestCase):
    def test_offered_only_when_ticked_and_listed(self):
        for ticked, listed, expected in ((False, True, False), (True, False, False), (True, True, True)):
            conn = connected(account_registration=ticked)
            conn.caps.offered = {"draft/account-registration": "email-required"} if listed else {}
            self.assertEqual(account_registration.offered(conn), expected)

    def test_answers(self):
        conn = connected(account_registration=True)
        conn.handle_line(":srv REGISTER VERIFICATION_REQUIRED Apple :Check your email")
        self.assertEqual(conn.verifying, "Apple")
        self.assertIn("Type /verify and the code to finish registering Apple", said(conn)[-1])
        conn.handle_command("verify", "123456")
        self.assertEqual(conn.sent[-1], "VERIFY Apple 123456")
        conn.handle_line(":srv VERIFY SUCCESS Apple :Account verified")
        self.assertEqual(
            said(conn)[-1],
            "Your account Apple is checked, and registered. The server said: Account verified.",
        )
        self.assertEqual(conn.verifying, "")
        conn.handle_line(":srv REGISTER SUCCESS Apple :Account created")
        self.assertEqual(said(conn)[-1], "Registered the account Apple. The server said: Account created.")

    def test_failures_are_always_said(self):
        conn = connected()
        conn.handle_line(":srv FAIL REGISTER WEAK_PASSWORD * :Password too weak")
        conn.handle_line(":srv FAIL VERIFY INVALID_CODE Apple :Wrong code")
        self.assertEqual(
            said(conn), ["Could not register: Password too weak.", "Could not check the code: Wrong code."]
        )

    def test_verify_needs_a_registration_and_a_code(self):
        conn = connected()
        conn.handle_command("verify", "123")
        self.assertEqual(said(conn)[-1], account_registration.NOTHING_TO_VERIFY)
        conn.verifying = "Apple"
        conn.handle_command("verify", "")
        self.assertEqual(said(conn)[-1], account_registration.VERIFY_USAGE)
        self.assertEqual(conn.sent, [])


class RegisterOwnWayTests(WindowTestCase):
    settings_changes = {"account_registration": True}

    def show_modal(self, dialog):
        if isinstance(dialog, RegisterDialog):
            for box in (dialog.email_box, dialog.password_box, dialog.again_box):
                box.SetValue("lisa@example.com" if box is dialog.email_box else "secret1")
            dialog.on_register(mock.Mock())
            return getattr(dialog, "ended", wx.ID_CANCEL)
        return super().show_modal(dialog)

    def test_sent_to_the_server_not_nickserv(self):
        conn = self.sign_in()
        conn.caps.offered = {"draft/account-registration": ""}
        conn.sent.clear()
        self.frame.commands.handle("/register")
        settle()
        self.assertEqual(conn.sent, ["REGISTER * lisa@example.com secret1"])
        spoken = " ".join(self.speaker.spoken)
        self.assertIn("Asked the server to register Apple, with lisa@example.com", spoken)
        self.assertNotIn("secret1", spoken + " ".join(self.lines()))

    def test_nickserv_when_the_server_has_no_way_of_its_own(self):
        conn = self.sign_in()
        conn.sent.clear()
        self.frame.commands.handle("/register")
        settle()
        self.assertEqual(conn.sent, ["PRIVMSG NickServ :REGISTER secret1 lisa@example.com"])


# ---- 3.16: real names ---------------------------------------------------------------------


class SetnameTests(unittest.TestCase):
    def test_off_says_where_to_switch_it_on(self):
        conn = connected()
        conn.handle_command("setname", "Lisa")
        self.assertIn("Alt+N", said(conn)[-1])
        self.assertEqual(conn.sent, [])

    def test_server_without_it(self):
        conn = connected(real_names=True)
        conn.handle_command("setname", "Lisa")
        self.assertEqual(said(conn)[-1], "This server cannot change your real name while you are connected.")

    def test_changing_yours_and_hearing_others(self):
        conn = connected(real_names=True)
        conn.caps.enabled.add("setname")
        conn.handle_command("setname", "")
        self.assertEqual(said(conn)[-1], "Usage: /setname and your new real name.")
        conn.handle_command("setname", "Lisa the Great")
        self.assertEqual(conn.sent[-1], "SETNAME :Lisa the Great")
        conn.handle_line(":Apple!u@h SETNAME :Lisa the Great")
        self.assertEqual(said(conn)[-1], "Your real name is now: Lisa the Great")
        conn.handle_line(":bob!u@h SETNAME :Robert")
        self.assertEqual(said(conn)[-1], "bob changed their real name to: Robert")
        self.assertTrue(conn.frame.messages[-1].skippable)
        conn.handle_line(":srv FAIL SETNAME INVALID_REALNAME :Too long")
        self.assertEqual(said(conn)[-1], "The server could not do SETNAME: Too long.")


# ---- 3.17: accounts and invites -----------------------------------------------------------


class AccountAndInviteTests(unittest.TestCase):
    def test_signing_in_and_out(self):
        conn = connected(account_notices=True)
        conn.handle_line(":bob!u@h ACCOUNT bob")
        conn.handle_line(":bob!u@h ACCOUNT robert")
        conn.handle_line(":bob!u@h ACCOUNT *")
        conn.handle_line(":Apple!u@h ACCOUNT Apple")
        self.assertEqual(
            said(conn),
            [
                "bob signed in to their account.",
                "bob signed in, as the account robert.",
                "bob signed out of their account.",
            ],
        )
        self.assertTrue(all(m.speak and m.skippable for m in conn.frame.messages))

    def test_someone_invites_another(self):
        conn = connected(invite_notices=True)
        conn.handle_line(":bob!u@h INVITE ann #test")
        self.assertEqual(said(conn), ["bob invited ann to #test."])
        self.assertFalse(conn.frame.messages[-1].mention)

    def test_invites_to_others_unsaid_when_off(self):
        conn = connected()
        conn.handle_line(":bob!u@h INVITE ann #test")
        self.assertEqual(said(conn), [])

    def test_your_own_invite_as_before(self):
        conn = connected(invite_notices=True)
        conn.handle_line(":bob!u@h INVITE Apple #secret")
        self.assertEqual(said(conn), ["bob invited you to #secret. Type /join #secret to go in."])
        self.assertTrue(conn.frame.messages[-1].mention)


# ---- 3.18: profiles --------------------------------------------------------------------------


def with_profiles():
    conn = connected(profiles=True)
    conn.caps.enabled.add(PROFILE_CAP)
    conn.sent.clear()
    return conn


class ProfileTests(unittest.TestCase):
    def test_describe(self):
        self.assertEqual(describe("bob", {}), "bob has no profile set.")
        self.assertEqual(
            describe("bob", {"status": "fishing", "pronouns": "he/him"}),
            "bob: pronouns he/him; status fishing.",
        )

    def test_off_and_not_offered(self):
        conn = connected()
        conn.handle_command("myprofile", "")
        self.assertIn("Alt+P", said(conn)[-1])
        conn = connected(profiles=True)
        conn.handle_command("myprofile", "")
        self.assertEqual(said(conn)[-1], "This server has no profiles (IRCv3 metadata).")
        self.assertEqual(conn.sent, [])

    def test_subscribed_when_welcomed(self):
        conn = make_connection(FakeFrame(profiles=True))
        conn.caps.enabled.add(PROFILE_CAP)
        conn.handle_line(":srv 001 Apple :Welcome")
        self.assertIn("METADATA * SUB " + " ".join(KEYS), conn.sent)

    def test_asking_gathers_one_line(self):
        conn = with_profiles()
        conn.profiles.ask("bob")
        self.assertEqual(conn.sent, ["METADATA bob GET " + " ".join(KEYS)])
        conn.handle_line(":srv 761 Apple bob pronouns * :he/him")
        conn.handle_line(":srv 766 Apple bob display-name :key not set")
        conn.handle_line(":srv FAIL METADATA KEY_NOT_SET bob homepage :key not set")
        self.assertEqual(said(conn), [])
        conn.handle_line(":srv 761 Apple bob status * :Gone fishing")
        self.assertEqual(said(conn), ["bob: pronouns he/him; status Gone fishing."])

    def test_nothing_set(self):
        conn = with_profiles()
        conn.profiles.ask("ann")
        for key in KEYS:
            conn.handle_line(f":srv 766 Apple ann {key} :key not set")
        self.assertEqual(said(conn), ["ann has no profile set."])

    def test_setting_and_clearing_yours(self):
        conn = with_profiles()
        conn.handle_command("myprofile", "pronouns she/her")
        self.assertEqual(conn.sent[-1], "METADATA * SET pronouns :she/her")
        conn.handle_line(":srv 761 Apple Apple pronouns * :she/her")
        self.assertEqual(said(conn)[-1], "Your pronouns are now: she/her")
        conn.handle_command("myprofile", "status")
        self.assertEqual(conn.sent[-1], "METADATA * SET status")
        conn.handle_line(":srv 766 Apple Apple status :key not set")
        self.assertEqual(said(conn)[-1], "Your status is cleared.")
        conn.handle_command("myprofile", "colour red")
        self.assertTrue(said(conn)[-1].startswith("Usage: /myprofile"))

    def test_changes_are_said_but_not_while_joining(self):
        conn = with_profiles()
        conn.handle_line("@batch=m1 :srv METADATA ann status * :Reading")
        self.assertEqual(said(conn), [])
        self.assertEqual(conn.profiles.known["ann"], {"status": "Reading"})
        conn.handle_line(":srv METADATA bob status * :Gone fishing")
        conn.handle_line(":srv METADATA bob status *")
        conn.handle_line(":srv METADATA #test status * :channel ones are left out")
        self.assertEqual(said(conn), ["bob set their status: Gone fishing.", "bob cleared their status."])

    def test_a_new_nickname_keeps_the_profile(self):
        conn = with_profiles()
        conn.handle_line("@batch=m1 :srv METADATA bob pronouns * :he/him")
        conn.handle_line(":bob!u@h NICK robert")
        self.assertEqual(conn.profiles.known["robert"], {"pronouns": "he/him"})

    def test_a_refusal_is_said(self):
        conn = with_profiles()
        conn.profiles.ask("bob")
        conn.handle_line(":srv FAIL METADATA RATE_LIMITED bob :Slow down")
        self.assertEqual(said(conn), ["The server could not do METADATA: Slow down."])
        self.assertEqual(conn.profiles.asking, {})

    def test_key(self):
        self.assertIn(("Ctrl+F12", "/profile", ""), DEFAULT_KEYS)
        self.assertIsNone(refused("Ctrl+F12"))


class ProfileWindowTests(WindowTestCase):
    settings_changes = {"people_list": True}

    def labels(self):
        menu = self.frame.people.menu()
        labels = [item.GetItemLabel() for item in menu.GetMenuItems() if not item.IsSeparator()]
        menu.Destroy()
        return labels

    def test_the_menu_item_only_when_on(self):
        self.sign_in()
        self.assertFalse(any("profi" in label for label in self.labels()))
        self.frame.settings = replace(self.frame.settings, profiles=True)
        self.assertIn("Their profi&le\tCtrl+F12", self.labels())

    def test_profile_command_asks_the_server(self):
        conn = self.sign_in()
        self.frame.commands.handle("/profile bob")
        settle()
        self.assertIn("Profiles are off", self.lines()[-1])
        self.frame.settings = replace(self.frame.settings, profiles=True)
        conn.caps.enabled.add(PROFILE_CAP)
        conn.sent.clear()
        self.frame.commands.handle("/profile bob")
        settle()
        self.assertEqual(conn.sent, ["METADATA bob GET " + " ".join(KEYS)])


if __name__ == "__main__":
    unittest.main()
