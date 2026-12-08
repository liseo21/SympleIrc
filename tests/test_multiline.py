"""Release 3.4: long and pasted messages as one message (multiline.py, IRCv3
draft/multiline), sending and receiving."""

import unittest
from dataclasses import replace

from support import FakeFrame, make_connection, registered

from simple_irc.network import multiline
from simple_irc.network.multiline import CAP, CONCAT, LINE_BREAK

LIMITS = "max-bytes=4096,max-lines=24"


def connected(multiline_on=True, value=LIMITS):
    conn = make_connection(FakeFrame(multiline=multiline_on))
    registered(conn, ("#test",))
    conn.caps.offered = {"batch": "", "server-time": "", CAP: value}
    conn.caps.enabled = {"batch", "server-time", CAP}
    conn.channel = "#test"
    return conn


def batch_lines(sent):
    """The PRIVMSG lines of the one batch sent: (joined on, text)."""
    start = next(i for i, line in enumerate(sent) if line.startswith("BATCH +"))
    ident = sent[start].split()[1][1:]
    assert sent[start] == f"BATCH +{ident} {CAP} #test", sent[start]
    end = sent.index(f"BATCH -{ident}")
    parts = []
    for line in sent[start + 1 : end]:
        tags, _, rest = line.partition(" ")
        assert f"batch={ident}" in tags
        parts.append((CONCAT in tags, rest.split(" :", 1)[1]))
    return parts


class AskingTests(unittest.TestCase):
    def test_off_at_first_and_not_asked_for(self):
        self.assertFalse(FakeFrame().settings.multiline)
        conn = make_connection()
        conn.caps.start()
        conn.handle_line(f":srv CAP * LS :batch {CAP}={LIMITS}")
        self.assertEqual(conn.sent[-1], "CAP REQ :batch")

    def test_asked_for_when_on(self):
        conn = make_connection(FakeFrame(multiline=True))
        conn.caps.start()
        conn.handle_line(f":srv CAP * LS :batch {CAP}={LIMITS}")
        self.assertEqual(conn.sent[-1], f"CAP REQ :batch {CAP}")

    def test_switched_on_and_off_while_connected(self):
        conn = connected(multiline_on=False)
        conn.caps.enabled.discard(CAP)
        conn.frame.settings = replace(conn.frame.settings, multiline=True)
        conn.caps.apply_settings()
        self.assertEqual(conn.sent[-1], f"CAP REQ :{CAP}")

    def test_limits(self):
        self.assertEqual(multiline.limits(LIMITS), (4096, 24))
        self.assertEqual(multiline.limits("max-bytes=4096"), (4096, multiline.MAX_LINES))
        self.assertEqual(multiline.limits("max-lines=500,max-bytes=9"), (9, multiline.MAX_LINES))
        self.assertEqual(multiline.limits(""), (0, multiline.MAX_LINES))


class SendingTests(unittest.TestCase):
    def test_a_long_message_goes_as_one(self):
        conn = connected()
        text = " ".join(f"word{n}" for n in range(200))
        self.assertEqual(conn.send_chat("#test", text), 1)
        parts = batch_lines(conn.sent)
        self.assertGreater(len(parts), 1)
        self.assertFalse(parts[0][0])
        self.assertTrue(all(join for join, _ in parts[1:]), "each part joins on to the one before")
        self.assertEqual("".join(piece for _, piece in parts), text, "no space lost")

    def test_pasted_lines_go_as_one(self):
        conn = connected()
        self.assertEqual(conn.send_chat("#test", "one\ntwo\nthree"), 1)
        self.assertEqual(batch_lines(conn.sent), [(False, "one"), (False, "two"), (False, "three")])

    def test_a_short_message_is_sent_as_always(self):
        conn = connected()
        self.assertEqual(conn.send_chat("#test", "hello"), 1)
        self.assertEqual(conn.sent[-1], "PRIVMSG #test :hello")

    def test_off_sends_separate_lines(self):
        conn = connected(multiline_on=False)
        self.assertEqual(conn.send_chat("#test", "one\ntwo"), 2)
        self.assertEqual(conn.sent[-2:], ["PRIVMSG #test :one", "PRIVMSG #test :two"])

    def test_without_the_server_offering_it(self):
        conn = connected()
        conn.caps.enabled.discard(CAP)
        self.assertEqual(conn.send_chat("#test", "one\ntwo"), 2)
        self.assertFalse(any(line.startswith("BATCH") for line in conn.sent))

    def test_too_big_for_the_server_goes_the_old_way(self):
        conn = connected(value="max-bytes=4096,max-lines=2")
        self.assertEqual(conn.send_chat("#test", "a\nb\nc"), 3)
        conn = connected(value="max-bytes=5")
        self.assertEqual(conn.send_chat("#test", "abc\ndef"), 2)
        self.assertFalse(any(line.startswith("BATCH") for line in conn.sent))

    def test_actions_are_never_batched(self):
        conn = connected()
        conn.send_chat("#test", "x " * 400, action=True)
        self.assertFalse(any(line.startswith("BATCH") for line in conn.sent))


class ReceivingTests(unittest.TestCase):
    def test_someone_elses_lines_are_put_back_together(self):
        conn = connected()
        conn.frame.messages.clear()
        conn.handle_line(f"@time=2026-12-08T10:00:00.000Z;msgid=abc :bob!u@h BATCH +b1 {CAP} #test")
        conn.handle_line(":bob!u@h PRIVMSG #test :not shown yet".replace(":bob", "@batch=b1 :bob"))
        self.assertEqual(conn.frame.messages, [], "nothing until it ends")
        conn.handle_line(f"@batch=b1;{CONCAT} :bob!u@h PRIVMSG #test : and joined")
        conn.handle_line("@batch=b1 :bob!u@h PRIVMSG #test :a new line")
        conn.handle_line(":bob!u@h BATCH -b1")
        texts = conn.frame.texts()
        self.assertEqual(len(texts), 1)
        self.assertIn(f"not shown yet and joined{LINE_BREAK}a new line", texts[0])
        self.assertIn("bob", texts[0])

    def test_an_empty_batch_shows_nothing(self):
        conn = connected()
        conn.frame.messages.clear()
        conn.handle_line(f":bob!u@h BATCH +b2 {CAP} #test")
        conn.handle_line(":bob!u@h BATCH -b2")
        self.assertEqual(conn.frame.messages, [])

    def test_lines_without_a_batch_are_as_always(self):
        conn = connected()
        conn.frame.messages.clear()
        conn.handle_line(":bob!u@h PRIVMSG #test :hello")
        self.assertEqual(len(conn.frame.texts()), 1)

    def test_a_server_that_never_ends_them(self):
        conn = connected()
        for n in range(multiline.MAX_OPEN + 5):
            conn.handle_line(f":bob!u@h BATCH +x{n} {CAP} #test")
        self.assertEqual(len(conn.multiline.arriving), multiline.MAX_OPEN)

    def test_a_new_connection_forgets_them(self):
        conn = connected()
        conn.handle_line(f":bob!u@h BATCH +b3 {CAP} #test")
        conn.caps.start()
        self.assertEqual(conn.multiline.arriving, {})


if __name__ == "__main__":
    unittest.main()
