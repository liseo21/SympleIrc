"""Shared helpers for the tests.

Importing this module first does two things:
- puts the program's src folder on the import path, so tests can import it;
- points APPDATA at a throwaway folder, so no test ever touches your real
  settings, scripts, sounds or connection log.

Run every test from the project folder with:
    python -m unittest discover -s tests
"""

import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

TEST_APPDATA = tempfile.mkdtemp(prefix="simpleirc-tests-")
os.environ["APPDATA"] = TEST_APPDATA

# Imported after the path is set up.
from simple_irc.settings.settings_store import DEFAULT_PROFILE, DEFAULT_SETTINGS  # noqa: E402


class Message:
    """One line the program showed, with everything it said about it."""

    def __init__(self, text, speak, chat, mention, sound, skippable, source):
        self.text = text
        self.speak = speak
        self.chat = chat
        self.mention = mention
        self.sound = sound
        self.skippable = skippable
        self.source = source

    def __repr__(self):
        return "Message(%r)" % self.text


class FakeFrame:
    """Stands in for the main window, recording what a connection asks it to do."""

    def __init__(self, **settings):
        self.settings = dict(DEFAULT_SETTINGS)
        self.settings.update(settings)
        self.connections = []
        self.messages = []
        self.links = []
        self.script_events = []

    def add_message(self, text, speak=False, chat=False, mention=False,
                    sound=None, skippable=False, source=None):
        if source is not None and len(self.connections) > 1:
            text = source.name + ", " + text
        self.messages.append(Message(text, speak, chat, mention, sound, skippable, source))

    def add_links(self, urls, nick, where, server):
        self.links.append((urls, nick, where, server))

    def fire_script_event(self, event, **ctx):
        self.script_events.append((event, ctx))

    def texts(self):
        return [m.text for m in self.messages]

    def last(self):
        return self.messages[-1]


def make_profile(**changes):
    profile = dict(DEFAULT_PROFILE)
    profile["id"] = "test0001"
    profile.update(changes)
    return profile


def make_connection(frame=None, **profile_changes):
    """A ServerConnection with no network: lines it sends are kept in conn.sent."""
    from simple_irc.network.server_connection import ServerConnection

    frame = frame or FakeFrame()
    conn = ServerConnection(frame, make_profile(**profile_changes))
    frame.connections.append(conn)
    conn.sent = []
    conn.send_raw = conn.sent.append
    return conn


def registered(conn, channels=("#test",)):
    """Make a connection look welcomed and in some channels."""
    conn.handle_line(":irc.example.net 001 %s :Welcome" % conn.nick)
    for channel in channels:
        conn.handle_line(":%s!u@h JOIN %s" % (conn.nick, channel))
    conn.sent.clear()
    conn.frame.messages.clear()
    conn.frame.script_events.clear()
    return conn
