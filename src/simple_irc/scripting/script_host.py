"""What scripts are allowed to do to the client. There is deliberately no way
to run programs or touch files. Also the scripts folder and the sample script."""

import os
import time

import wx

from simple_irc.ui import sounds, speech


def scripts_folder():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "SimpleIRC", "scripts")


EXAMPLE_SCRIPT = """; Example extension script for Simple IRC Client.
;
; This file is called example.txt, so it is NOT running. To use it, rename it
; to example.mrc and type /reload. Only files ending in .mrc are loaded.
;
; Lines starting with a semicolon are notes. Everything here is a small
; subset of the mIRC scripting language. Type /help scripts for the list.

; An alias is your own command. Type: /hi bob
alias hi echo Hello $1, welcome to $network

; An alias can give back an answer with return, and be used as $double(5)
alias double return $calc($1 * 2)

; Speak a message out loud when somebody says the word "apple" in a channel
on *:TEXT:*apple*:#:{
  speak $nick mentioned apple in $chan
}

; Greet people who join, but not yourself
on *:JOIN:#:{
  if ($nick != $me) { echo $nick joined $chan on $network }
}

; Answer a simple command. Be careful with auto-replies: other people's
; scripts may reply back to yours, and that can turn into a flood.
on *:TEXT:!time:#:{
  msg $chan The time here is $time
}

; Keep a count between runs. Variables that start with % are remembered.
on *:TEXT:!count:#:{
  inc %count
  msg $chan I have been asked $+ $chr(32) $+ %count times
}

; A timer: after 10 seconds, speak a reminder, once
alias remind timerremind 1 10 speak Time to check the channel
"""


def make_example_script():
    """Create the scripts folder, with a sample that is switched off."""
    folder = scripts_folder()
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "example.txt")
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(EXAMPLE_SCRIPT)
    except OSError:
        pass


class ScriptHost:
    """The only things a script is allowed to do to the client.
    There is deliberately no way to run programs or touch files.

    Everything a script sends goes to one server: the one the event came from,
    or the server you are on if you typed the command yourself."""

    def __init__(self, frame):
        self.f = frame
        self.current = None   # the server for what is running now, set by the window
        self.sends = []
        self.warned = False

    def conn(self):
        """The server a script is working with right now."""
        return self.current if self.current is not None else self.f.active

    def ready(self):
        conn = self.conn()
        if conn is None or not conn.connected:
            self.f.add_message("A script tried to send something while you are not connected.", speak=True)
            return False
        # A speed limit, so a script cannot flood the server and get you banned.
        now = time.time()
        self.sends = [t for t in self.sends if now - t < 5]
        if len(self.sends) >= 8:
            if not self.warned:
                self.warned = True
                self.f.add_message("A script is sending too fast. Some messages were not sent.", speak=True)
            return False
        self.warned = False
        self.sends.append(now)
        return True

    def echo(self, text):
        self.f.add_message(text, speak=True, source=self.current)

    def report(self, text):
        self.f.add_message(text, speak=True)

    def send_message(self, target, text):
        if not self.ready():
            return
        conn = self.conn()
        text = text[:400]
        conn.send_raw("PRIVMSG %s :%s" % (target, text))
        if target[:1] in ("#", "&"):
            conn.add_message(conn.channel_label(target, "You: " + text))
        else:
            conn.add_message("You to %s: %s" % (target, text))

    def send_action(self, target, text):
        if not self.ready():
            return
        conn = self.conn()
        text = text[:400]
        conn.send_raw("PRIVMSG %s :\x01ACTION %s\x01" % (target, text))
        conn.add_message(conn.channel_label(target, "* %s %s" % (conn.nick, text)))

    def send_notice(self, target, text):
        if not self.ready():
            return
        conn = self.conn()
        text = text[:400]
        conn.send_raw("NOTICE %s :%s" % (target, text))
        conn.add_message("Notice to %s: %s" % (target, text))

    def raw(self, line):
        if self.ready():
            self.conn().send_raw(line)

    def client_command(self, line):
        self.f.handle_command(line if line.startswith("/") else "/" + line,
                              connection=self.conn())

    def speak(self, text):
        if speech.SPEAKER is not None:
            try:
                speech.SPEAKER.speak(text, interrupt=False)
            except Exception:
                pass

    def play(self, name):
        if name in self.f.sound_files:
            self.f.play_sound(name)
            return
        if not name.lower().endswith(".wav"):
            return
        path = name if os.path.isabs(name) else os.path.join(scripts_folder(), name)
        if os.path.isfile(path):
            sounds.play_file(path)

    def my_nick(self):
        conn = self.conn()
        return conn.nick if conn else ""

    def server_name(self):
        conn = self.conn()
        return conn.settings["server"] if conn else ""

    def network_name(self):
        conn = self.conn()
        return conn.name if conn else ""

    def active_channel(self):
        conn = self.conn()
        return (conn.channel or "") if conn else ""

    def schedule(self, seconds, function):
        # A timer keeps working with the server it was set up on.
        conn = self.current

        def run():
            previous = self.current
            self.current = conn
            try:
                function()
            finally:
                self.current = previous

        return wx.CallLater(int(seconds * 1000), run)
