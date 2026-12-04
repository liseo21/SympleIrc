"""Reading IRC lines, channel names and text decoding (irc_protocol.py)."""

import unittest

import support  # noqa: F401  (sets up the path and a safe APPDATA)
from simple_irc.protocol.irc_protocol import decode_line, is_ctcp_request, parse_channels, parse_line


class ParseLineTests(unittest.TestCase):
    def test_full_line_with_prefix_and_trailing(self):
        self.assertEqual(
            parse_line(":bob!user@host PRIVMSG #chan :hello there"),
            ("bob", "PRIVMSG", ["#chan", "hello there"]),
        )

    def test_no_prefix(self):
        self.assertEqual(parse_line("PING :irc.example.net"), ("", "PING", ["irc.example.net"]))

    def test_command_is_upper_cased(self):
        self.assertEqual(parse_line("ping :x")[1], "PING")

    def test_server_prefix_keeps_whole_name(self):
        self.assertEqual(parse_line(":irc.example.net 001 Apple :Welcome")[0], "irc.example.net")

    def test_numeric_with_middle_params(self):
        self.assertEqual(
            parse_line(":srv 332 Apple #chan :the topic"),
            ("srv", "332", ["Apple", "#chan", "the topic"]),
        )

    def test_trailing_may_be_empty(self):
        self.assertEqual(parse_line(":a!b@c PRIVMSG #x :")[2], ["#x", ""])

    def test_trailing_keeps_colons_and_spaces(self):
        self.assertEqual(parse_line(":a PRIVMSG #x :a :b  c")[2], ["#x", "a :b  c"])

    def test_no_trailing(self):
        self.assertEqual(parse_line(":a!b@c JOIN #chan"), ("a", "JOIN", ["#chan"]))

    def test_empty_and_prefix_only_lines(self):
        self.assertEqual(parse_line(""), ("", "", []))
        self.assertEqual(parse_line(":onlyprefix"), ("", "", []))

    def test_message_tags_are_not_understood_yet(self):
        # Recorded as it is today: IRCv3 tags are not stripped, so the tag
        # block is read as the command. Step 3 of the plan changes this.
        nick, command, _ = parse_line("@time=2026-01-01T00:00:00Z :a!b@c PRIVMSG #x :hi")
        self.assertEqual(command, "@TIME=2026-01-01T00:00:00Z")


class ParseChannelsTests(unittest.TestCase):
    def test_adds_hash_and_splits_on_commas_and_spaces(self):
        self.assertEqual(parse_channels("linux, python  ##test"), ["#linux", "#python", "##test"])

    def test_keeps_ampersand_channels(self):
        self.assertEqual(parse_channels("&local"), ["&local"])

    def test_drops_repeats_ignoring_case(self):
        self.assertEqual(parse_channels("#A, #a, a"), ["#A"])

    def test_empty(self):
        self.assertEqual(parse_channels(""), [])
        self.assertEqual(parse_channels(" , ,"), [])


class DecodeLineTests(unittest.TestCase):
    def test_utf8(self):
        self.assertEqual(decode_line("café 👍".encode("utf-8")), "café 👍")

    def test_windows_text_falls_back(self):
        self.assertEqual(decode_line("café".encode("cp1252")), "café")

    def test_undecodable_bytes_do_not_raise(self):
        self.assertIsInstance(decode_line(b"\x81\x8d\x8f"), str)


class CtcpTests(unittest.TestCase):
    def test_request(self):
        self.assertTrue(is_ctcp_request("\x01VERSION\x01"))

    def test_action_is_not_a_request(self):
        self.assertFalse(is_ctcp_request("\x01ACTION waves\x01"))

    def test_plain_text(self):
        self.assertFalse(is_ctcp_request("hello"))


if __name__ == "__main__":
    unittest.main()
