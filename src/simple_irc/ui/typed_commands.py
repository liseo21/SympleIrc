"""What happens when you press Enter in the typing box, and the slash commands
that belong to the whole program. Commands that act on one server (join, part,
nick ...) are in connection_commands.py."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.network import client_certificate
from simple_irc.network.connection_commands import CONNECTION_COMMANDS
from simple_irc.protocol.irc_protocol import irc_lower
from simple_irc.settings.settings_store import MAX_IGNORED, SPEECH_MODES
from simple_irc.ui.links_support import copy_to_clipboard

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

NO_SERVER = "No server is set up. Press Control+comma to add one."

HELP = (
    "Commands: /join channel, /part, /nick newname, /msg name message, "
    "/me action, /quit. Anything else you type is sent to the channel. "
    "Control 1 to 9 repeat the latest messages. Control 0 repeats the last mention. "
    "Control up and down step through everything printed. "
    "Control left and right step through messages from other people. "
    "Control comma, or slash settings, opens the settings window. "
    "Slash channel name switches where you type. Slash channels lists your channels. "
    "Slash reconnect connects again. Slash join channel key joins a channel with a key. "
    "Slash kick name reason removes someone, if you are an operator. "
    "Slash servers lists your servers. Slash server name switches to one, "
    "and Control Page Up and Page Down go to the previous and next server. "
    "Slash connect and slash disconnect start and stop a server. "
    "To sign in to a server, put your login name and password in its settings, "
    "or a certificate file to sign in without a password. "
    "Slash fingerprint says your certificate's fingerprints, and copies one. "
    "Control L lists the links people have posted, and you can copy one or open it. "
    "Control Shift C copies the newest link. "
    "Slash copylink and slash openlink take a number, so slash copylink 2 is the second newest. "
    "Slash scripts lists your scripts. Slash load, unload and reload manage them. "
    "Slash timers off stops every script timer. "
    "A script asks you before it first sends a line straight to the server. "
    "Slash scriptraw lists the scripts you allowed, and slash scriptraw forget name takes it back. "
    "Slash speakown, or Alt W, switches speaking your own messages on or off. "
    "Slash ignore name hides everything that person sends you, slash unignore name lets them back, "
    "and slash ignore on its own lists who you ignore. "
    "Control N lists who is in the channel. Slash names says it instead. "
    "Slash query name talks privately with someone, and slash close ends it. "
    "Control U, or slash unread, says which channels and conversations have new messages, "
    "and Control J goes to the first and reads the latest of them. "
    "Slash speak mentions speaks only messages that mention you in the channel or conversation "
    "you are in, slash speak off keeps it silent, slash speak all speaks everything again, "
    "and slash speak on its own says which it is. "
    "Other words that count as mentions are in settings. "
    "In the typing box, Up and Down bring back what you typed, and Tab finishes a name. "
    "Slash topic says the topic, and slash topic text changes it. "
    "Slash whois name says who someone is. Slash away reason marks you away, "
    "and slash away on its own marks you back. "
    "Slash notice name message sends a notice. Slash invite name invites someone to the channel. "
    "Slash mode says the channel modes, and slash mode plus o name makes someone an operator. "
    "Slash raw, or slash quote, sends a line to the server as it is. "
    "Control F, or slash find text, searches the messages, going back from where you are. "
    "F3 finds the next older match, and Shift F3 the next newer one. "
    "Control T says when the line you are on arrived. "
    "Showing the time on each line, and keeping chat logs, are in settings. "
    "Slash logs opens the chat logs folder. "
    "Separate windows for each server, channel and conversation can be switched on in settings. "
    "Then the Windows list, Alt N, shows them, with All messages first. "
    "Control Tab and Control Shift Tab go to the next and previous window, and Alt 1 to 9 go to one. "
    "Slash windows lists them, slash window name goes to one, and slash close closes the one you are in. "
    "A list of the people in the channel you are in can be shown beside the messages, also in settings. "
    "Alt P goes to it. Enter puts a name in the typing box, and the Applications key gives a menu "
    "to talk privately, ask who they are, change their rank or kick them. "
    "Sounds and quiet mode are in settings. Slash help says all this again."
)


class TypedCommands:
    """Handling what you type."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def on_enter(self, event: wx.CommandEvent) -> None:
        frame = self.frame
        text = frame.input_box.GetValue().strip()
        if not text:
            return
        frame.input_box.Clear()
        frame.typing.history.add(text)
        if text.startswith("/"):
            self.handle(text)
            return
        conn = frame.servers.active
        if conn is None:
            self.say(NO_SERVER)
            return
        if frame.buffers.in_status_window():
            frame.input_box.SetValue(text)  # kept, so it can be sent from the right window
            self.say(
                "This is the server's status window, so that was not sent. "
                "Go to a channel or conversation first."
            )
            return
        private = bool(conn.channel) and conn.channel[:1] not in ("#", "&")
        if frame.scripting.engine is not None:
            ctx = {
                "nick": conn.nick,
                "chan": "" if private else conn.channel or "",
                "target": conn.channel or "",
                "text": text,
                "server": conn.name,
            }
            if frame.scripting.run_event("INPUT", ctx):
                return  # a script used halt, so this is not sent
        if not conn.connected:
            conn.add_message("Not connected, so that was not sent.", speak=True)
        elif conn.channel:
            conn.send_chat(conn.channel, text)
            logged = f"{conn.nick}: {text}"
            if private:
                conn.show_own("You to " + conn.channel + ": " + text, conn.channel, logged)
            else:
                conn.show_own(conn.channel_label(conn.channel, "You: " + text), conn.channel, logged)
        else:
            conn.add_message("You are not in a channel. Type /join and a channel name.", speak=True)

    def speak_own(self, argument: str) -> None:
        """/speakown switches speaking your own messages on or off.
        /speakown on and /speakown off set it either way."""
        choice = argument.strip().lower()
        if choice not in ("", "on", "off"):
            self.say("Usage: /speakown, or /speakown on, or /speakown off")
            return
        on = not self.frame.settings.speak_own if not choice else choice == "on"
        self.frame.set_speak_own(on, announce=True)

    def ignore(self, argument: str) -> None:
        """/ignore lists who you ignore. /ignore name adds someone."""
        ignored = self.frame.settings.ignored
        if not argument:
            if ignored:
                self.say("You are ignoring: " + ", ".join(ignored) + ".")
            else:
                self.say("You are not ignoring anyone. Type /ignore and a name to start.")
            return
        nick = argument.split()[0].lstrip("@+%&~")
        if not nick:
            self.say("Usage: /ignore name")
            return
        if any(c in nick for c in "!@*?"):
            self.say("Type just the nickname, like /ignore bob.")
            return
        if "." in nick:
            self.say("That is a server, not a person. Messages from the server itself are never hidden.")
            return
        key = irc_lower(nick)
        conn = self.frame.servers.active
        if conn is not None and irc_lower(conn.nick) == key:
            self.say("That is you, so you cannot ignore it.")
            return
        if any(irc_lower(name) == key for name in ignored):
            self.say(f"{nick} is already ignored.")
            return
        if len(ignored) >= MAX_IGNORED:
            self.say(f"Your ignore list is full, at {MAX_IGNORED} names. Use /unignore to make room.")
            return
        saved = self.frame.set_ignored((*ignored, nick))
        note = "" if saved else " This could not be saved, so it lasts until you close the program."
        self.say(
            f"Ignoring {nick}. Nothing they send you will be shown or spoken. "
            f"/unignore {nick} undoes it.{note}"
        )

    def unignore(self, argument: str) -> None:
        """/unignore name takes someone off the ignore list."""
        if not argument:
            self.say("Usage: /unignore name. Type /ignore to hear who you ignore.")
            return
        nick = argument.split()[0].lstrip("@+%&~")
        key = irc_lower(nick)
        ignored = self.frame.settings.ignored
        kept = tuple(name for name in ignored if irc_lower(name) != key)
        if len(kept) == len(ignored):
            self.say(f"{nick} is not on your ignore list.")
            return
        saved = self.frame.set_ignored(kept)
        note = "" if saved else " This could not be saved."
        self.say(f"No longer ignoring {nick}.{note}")

    def fingerprint(self) -> None:
        """/fingerprint: your certificate's fingerprints, for networks that ask you to register them."""
        conn = self.frame.servers.active
        if conn is None:
            self.say(NO_SERVER)
            return
        path = conn.profile.certificate
        if not path:
            self.say(f"{conn.name} has no certificate file. Add one in its settings, with Control+comma.")
            return
        prints = client_certificate.fingerprints(path)
        if not prints:
            self.say(f"The certificate file {path} could not be read.")
            return
        for kind, value in prints.items():
            self.frame.add_message(f"{kind} fingerprint: {value}")
        copied = "The SHA-512 one is copied. " if copy_to_clipboard(prints["SHA-512"]) else ""
        self.say(
            f"Your certificate's fingerprints for {conn.name} are in the message list. {copied}"
            "On Libera.Chat you do not need them: connect with the certificate while signed in "
            "with your password, then type /msg NickServ CERT ADD."
        )

    def speak_place(self, argument: str) -> None:
        """/speak all|mentions|off: what is spoken in the channel or conversation you are in.
        /speak on its own says which it is."""
        choice = argument.strip().lower()
        if choice not in ("", *SPEECH_MODES):
            self.say("Usage: /speak all, /speak mentions, or /speak off")
            return
        conn = self.frame.servers.active
        if conn is None:
            self.say(NO_SERVER)
            return
        place = conn.channel
        if not place:
            self.say("You are not in a channel or conversation. Join one first.")
            return
        what = {
            "all": f"Everything in {place} is spoken.",
            "mentions": f"In {place}, only messages that mention you are spoken.",
            "off": f"Nothing in {place} is spoken.",
        }
        if not choice:
            self.say(what[conn.speech_mode(place)] + " Change it with /speak all, mentions or off.")
            return
        saved = self.frame.set_place_speech(conn.profile.id, place, choice)
        self.say(what[choice] if saved else what[choice] + " This could not be saved.")

    def handle(self, text: str, connection: ServerConnection | None = None) -> None:
        """Run a slash command. connection is the server it is for, which is
        the active server unless a script says otherwise."""
        frame = self.frame
        pieces = text[1:].split(" ", 1)
        command = pieces[0].lower()
        argument = pieces[1].strip() if len(pieces) > 1 else ""

        if command == "settings":
            frame.open_settings()
        elif command == "quit":
            frame.Close()
        elif command == "help":
            self.say(HELP)
        elif command == "speakown":
            self.speak_own(argument)
        elif command == "ignore":
            self.ignore(argument)
        elif command == "unignore":
            self.unignore(argument)
        elif command == "unread":
            frame.places.summary()
        elif command == "speak":
            self.speak_place(argument)
        elif command == "find":
            frame.finding.find(argument)
        elif command == "logs":
            frame.finding.open_logs()
        elif command in ("windows", "window"):
            frame.buffers.command(command, argument)
        elif command == "close" and connection is None and frame.buffers.close_shown():
            pass  # closed the window you are in
        elif command == "fingerprint":
            self.fingerprint()
        elif command in ("servers", "server", "connect", "disconnect"):
            frame.servers.command(command, argument)
        elif command in ("links", "copylink", "openlink"):
            frame.links.command(command, argument)
        elif command in ("load", "unload", "reload", "scripts", "timers", "scriptraw"):
            frame.scripting.command(command, argument)
        else:
            conn = connection or frame.servers.active
            if command in CONNECTION_COMMANDS:
                if conn is None:
                    self.say(NO_SERVER)
                else:
                    conn.handle_command(command, argument)
            elif not frame.scripting.run_alias(command, argument, conn):
                self.say("Unknown command. Type /help for the list.")
