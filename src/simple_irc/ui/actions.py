"""Every action the program can do, said in words (release 2.1), for the actions
window (actions_dialog.py, Control+K).

ACTIONS is (command, what it does). The command is what a key or the window
runs: one ending in " ..." is put in the typing box for you to finish, as with
the keys (key_bindings.py). Each command the program knows by name has at least
one action here, and so does each key it comes with; test_actions.py checks.

An action's key, if it has one, is found in the key table, so your own /bind
choices show too, and a key you bind to something not listed here is shown as
"Your key"."""

from __future__ import annotations

from dataclasses import dataclass

from simple_irc.settings.key_bindings import FINISH, key_table, spoken_key

ORDINALS = ("", "", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th", "9th")

ACTIONS: tuple[tuple[str, str], ...] = (
    # Talking
    ("/join ...", "Join a channel"),
    ("/part ...", "Leave a channel"),
    ("/msg ...", "Send a private message to someone"),
    ("/query ...", "Talk privately with someone, in a conversation of its own"),
    ("/close ...", "Close a conversation, or leave a channel"),
    ("/me ...", "Describe an action, such as /me waves"),
    ("/amsg ...", "Send a message to every channel you are in on this server"),
    ("/notice ...", "Send a notice to someone or a channel"),
    ("/nick ...", "Change your nickname"),
    ("/away ...", "Mark yourself away, or back with nothing after it"),
    ("/topic", "Say the topic of the channel you are in"),
    ("/topic ...", "Change the topic of the channel you are in"),
    ("/invite ...", "Invite someone to a channel"),
    ("/kick ...", "Remove someone from the channel, if you are an operator"),
    ("/mode ...", "Say or change channel modes, such as /mode +o name"),
    ("/channel ...", "Switch to one of your channels to type in"),
    ("/channels", "List the channels you are in"),
    ("/list", "Open the server's channel list, to find channels to join"),
    ("/history", "Ask the server for the latest messages where you are talking"),
    ("/reply", "Reply to the message you are on, or the newest one here"),
    ("/reply off", "Stop replying to a message"),
    ("/react", "React to the message you are on, or the newest one here"),
    ("/deletemessage", "Delete your message, the one you are on or your newest here"),
    ("/thread", "Show the conversation a message belongs to, with every reply"),
    ("/unreact", "Take back your reaction to a message"),
    ("/savemessage", "Save the message you are on, or the newest, to keep"),
    ("/saved", "List your saved messages, to copy or remove"),
    ("/profile", "Say someone's profile, such as their pronouns and status"),
    ("/myprofile", "Say your own profile"),
    ("/myprofile ...", "Set or clear your pronouns, status, name or homepage"),
    ("/setname ...", "Change your real name while connected"),
    ("/sayas", "List the words and names said another way"),
    ("/sayas ...", "Change how a word or name is spoken, such as ty = thank you"),
    (
        "/remind ...",
        "Remind me of something later, such as 10m check the oven, at 15:30 call mum, or every 1h stretch",
    ),
    ("/later ...", "Send a message here later, such as 5m see you soon, or at 9:00 good morning"),
    ("/reminders", "Say the reminders and messages waiting, to cancel"),
    ("/channelwords", "Say this channel's own mention words"),
    ("/channelwords ...", "Add words that count as mentions in this channel only"),
    ("/tell ...", "Send someone a message when they are next seen, such as bob see you at 8"),
    ("/tell", "Say the messages waiting for people, to cancel"),
    ("/channelvoice ...", "Give this channel a Windows voice of its own: list, a number, speed, or off"),
    ("/exportsaved", "Export your saved messages to a text file"),
    ("/answer ...", "Answer whoever last sent you a private message, from anywhere"),
    ("/answer", "Say who last sent you a private message"),
    ("/peek ...", "Hear another channel's last messages without going there"),
    ("/phrase", "Say your saved phrases"),
    ("/phrase add ...", "Save a phrase, such as hi = Hello everyone"),
    *((f"/phrase {n}", f"Put saved phrase {n} in the typing box") for n in range(1, 10)),
    ("/quiethours", "Say your quiet hours"),
    ("/quiethours ...", "Set quiet hours, such as 22:00 7:00, or off"),
    ("/hush", "Say who is hushed"),
    ("/hush ...", "Hush someone: their messages are shown but not spoken"),
    ("/unhush ...", "Have someone's messages spoken again"),
    ("/speakwords", "Say how much of a long new message is said"),
    ("/speakwords ...", "Say at most this many words of a new message, such as 40, or off"),
    ("/personsound", "Say who has a sound of their own"),
    ("/personsound ...", "Give someone a sound of their own, such as bob join, or bob off"),
    ("/last ...", "Say what someone last said, and where"),
    ("/seen ...", "Say when someone was last around, and what they did"),
    ("/stats", "Say how busy this channel has been, and who said the most"),
    ("/snooze", "Say whether this channel is snoozed"),
    ("/snooze ...", "Speak only mentions here for a while, such as 30m, or off"),
    ("/length", "Say how long the message you are typing is"),
    ("/fix ...", "Correct a word in what you just sent, such as teh the"),
    ("/active", "Say who has spoken in this channel in the last 10 minutes"),
    ("/cite", "Put the message you are on in the typing box, in quotes"),
    ("/where", "Say where you are: channel, server, people, and your choices for it"),
    ("/oldtopic", "Say this channel's topic before it last changed"),
    ("/pin", "Make this channel or conversation a favourite"),
    ("/unpin", "Stop this channel or conversation being a favourite"),
    ("/pinned", "List your favourite channels"),
    ("/pinned next", "Go to your next favourite channel"),
    ("/lag", "Say how long the server takes to answer"),
    ("/calc ...", "Work out a sum, such as 12*7+3"),
    ("/roll", "Roll a six-sided die, or dice such as 2d6"),
    ("/pick ...", "Pick one of some choices at random"),
    ("/typing", "Say who is typing here right now"),
    ("/faster", "Make the program's own voice faster"),
    ("/slower", "Make the program's own voice slower"),
    ("/catchup", "Say what was said in this channel while you were away"),
    ("/snoozeall", "Say whether every channel is snoozed"),
    ("/snoozeall ...", "Speak only mentions in every channel for a while, such as 30m, or off"),
    ("/from ...", "Say someone's last messages here, such as bob"),
    ("/copylast", "Copy the newest message here"),
    ("/copylast ...", "Copy the last few messages here, such as 3"),
    ("/letters ...", "Spell a nickname or word letter by letter"),
    ("/joined", "Say who joined or left this channel in the last 10 minutes"),
    ("/busiest", "Say which of your channels are busiest"),
    ("/whoami", "Say your nickname, server, away and channels"),
    ("/nicks ...", "Say the nicknames someone has used, such as bob"),
    ("/mentioned", "Start an answer to whoever last mentioned you here"),
    ("/awaylist", "Say who in this channel is away"),
    ("/uptime", "Say how long the program and each server have been running"),
    ("/readall", "Mark every channel and conversation read"),
    ("/back", "Go back to the channel you were in before"),
    ("/topicwho", "Say who set this channel's topic, and when"),
    ("/count apple", "Say how often a word came up in this channel"),
    ("/stopwatch", "Start the stopwatch, or say how long it has run"),
    ("/stopwatch stop", "Stop the stopwatch"),
    ("/clock", "Say the time and date"),
    ("/rejoin", "Leave this channel and join it again"),
    ("/ops", "Say who the operators are in this channel"),
    ("/random", "Pick someone in this channel by chance"),
    ("/soundsoff", "Sounds off for 30 minutes, or back on"),
    ("/soundsoff 10m", "Sounds off for 10 minutes"),
    ("/closeall", "Close every private conversation"),
    ("/topwords", "Say the words used most in this channel"),
    ("/clear", "Empty the message list here (chat logs are kept)"),
    ("/waitfor bob", "Tell me when someone next speaks"),
    ("/waitfor stop", "Stop waiting for anyone"),
    ("/created", "Say when this channel was made"),
    ("/whosaid apple", "Say who last said a word here"),
    ("/sayagain", "Say the last thing said again"),
    ("/awayfor 30m lunch", "Away for a while, then back by yourself"),
    ("/lastprivate", "Say your last private message"),
    ("/quietest", "Say which of your channels have been quiet longest"),
    ("/nowplaying", "Say in this channel what is playing in Spotify, YouTube and others"),
    ("/nowplaying me", "Hear what is playing, without sending it"),
    ("/np", "Say in this channel what is playing, the short way"),
    ("/nowplaying words ...", "Your own words for /nowplaying, or off"),
    ("/media pause", "Play or pause your music or video"),
    ("/media next", "Skip to the next song"),
    ("/media back", "Go back to the previous song"),
    ("/media shuffle", "Shuffle on or off in your player"),
    ("/media repeat", "Repeat off, all, or this song, in turn"),
    ("/songs", "Say the last songs heard"),
    ("/until 17:00", "Say how long until a time"),
    ("/media where", "Say how far through the song or video"),
    ("/media forward 30s", "Jump ahead in the song or video"),
    ("/media rewind 30s", "Jump back in the song or video"),
    ("/todo", "Read your to-do list"),
    ("/todo ...", "Add to your to-do list"),
    ("/todo done 1", "Cross an item off your to-do list"),
    ("/media sleep 30m", "Pause your player after a while"),
    ("/media sleep off", "Stop the sleep timer"),
    ("/convert 5 km to miles", "Convert units"),
    ("/battery", "Say the battery level"),
    ("/volume", "Say the computer's volume"),
    ("/volume up", "Make the computer louder"),
    ("/volume down", "Make the computer quieter"),
    ("/volume mute", "Turn the computer's sound off or on"),
    ("/slap ...", "Slap someone with a large trout"),
    ("/slap words ...", "Your own words for /slap, or off"),
    ("/pc", "Say how long the computer has been on, its memory and free space"),
    ("/flip", "Toss a coin"),
    ("/flip send", "Toss a coin, and send it to the channel"),
    ("/wifi", "Say your Wi-Fi network and its signal"),
    ("/days 25 dec", "Say how many days until a date"),
    ("/pomodoro start", "Start a focus timer: 25 minutes of work, 5 of break"),
    ("/pomodoro", "Say where the focus timer is"),
    ("/pomodoro stop", "Stop the focus timer"),
    ("/breathe", "A calm breathing guide for one minute"),
    ("/breathe stop", "Stop the breathing guide"),
    ("/countdown 10", "Count down out loud from 10"),
    ("/countdown stop", "Stop the countdown"),
    ("/moon", "Say the moon's phase tonight"),
    ("/morse hello", "Play words as Morse code beeps"),
    ("/morse stop", "Stop the Morse code"),
    ("/follow", "The earlier message from the same person, Alt+Shift+Up"),
    ("/follow next", "The later message from the same person, Alt+Shift+Down"),
    ("/topics", "List this channel's topics since you joined"),
    ("/oldest", "Jump to the oldest message, Alt+Shift+Home"),
    ("/newest", "Jump to the newest message, Alt+Shift+End"),
    ("/mentionback", "The earlier message that names you, Control+Shift+Page Up"),
    ("/mentionnext", "The later message that names you, Control+Shift+Page Down"),
    ("/linkback", "The earlier message that has a link, Alt+Shift+F1"),
    ("/linknext", "The later message that has a link, Alt+Shift+F2"),
    ("/questionback", "The earlier message that asks a question, Alt+Shift+F5"),
    ("/questionnext", "The later message that asks a question, Alt+Shift+F6"),
    ("/speakerback", "Back to where the person before started talking, Alt+Shift+F7"),
    ("/speakernext", "On to where someone else starts talking, Alt+Shift+F8"),
    ("/position", "Say where you are reading: message number, who and when, Alt+Shift+H"),
    ("/mark", "Mark the message you are on, Alt+Shift+X"),
    ("/gomark", "Go back to the message you marked, Alt+Shift+J"),
    ("/answerthis", "Answer whoever sent the message you are on, Alt+Shift+Y"),
    ("/copythis", "Copy the message you are on, Alt+Shift+E"),
    ("/openthis", "Open the link in the message you are on, Alt+Shift+U"),
    ("/aboutthis", "About whoever sent the message you are on, Alt+Shift+V"),
    ("/privatethis", "Talk privately with whoever sent the message you are on, Alt+Shift+F9"),
    ("/forwardthis ...", "Send the message you are on to someone, privately, Alt+Shift+F11"),
    ("/readon", "Read every message from the one you are on to the newest, Alt+Shift+G"),
    ("/ago ...", "Go to the first message from a while ago, such as /ago 10m"),
    ("/return", "Go back to where you were reading before a jump, Alt+Shift+Z"),
    ("/gothere", "Go to the channel the message you are on came from, Alt+Shift+Enter"),
    ("/hidewords", "Say the words that hide messages"),
    ("/hidewords ...", "Hide channel messages with these words, or off"),
    ("/channelnote", "Say your note for this channel"),
    ("/channelnote ...", "Save a note for this channel, said when you go there, or off"),
    # Reading
    ("/repeat 1", "Repeat the latest message"),
    *((f"/repeat {n}", f"Repeat the {ORDINALS[n]} latest message") for n in range(2, 10)),
    ("/repeat mention", "Repeat the last message that mentions you"),
    ("/unread", "Say which channels and conversations have new messages"),
    ("/jump", "Go to the first channel with new messages, and read them"),
    ("/when", "Say when the line you are on arrived"),
    ("/find", "Find text in the messages"),
    ("/findnext", "Find the next older match"),
    ("/findprevious", "Find the next newer match"),
    ("/readlog", "Read your chat logs in the program"),
    ("/logs", "Open the chat logs folder"),
    ("/spell", "Say the misspelt words in the typing box, and again for spellings"),
    # People
    ("/people", "List who is in the channel, in a window"),
    ("/names", "Say who is in the channel"),
    ("/whois ...", "Find out about someone"),
    ("/info", "Show who someone is in a window"),
    ("/missed", "List the mentions and private messages you missed"),
    ("/bold", "Start or end bold in what you type"),
    ("/colour", "Choose a colour for what you type next"),
    ("/backup", "Back up your settings, sounds and scripts to one zip file"),
    ("/restore", "Restore your settings from a backup"),
    ("/bouncer", "The networks on a soju bouncer; /bouncer add name adds one"),
    ("/channelsettings", "The channel's settings: topic, modes and bans"),
    ("/ban ...", "Ban someone from the channel, if you are an operator"),
    ("/addline", "Keep this line, to send with the next ones"),
    ("/channelnoise next", "Show all, some or none of the joins and leaves in this channel"),
    ("/channelnoise", "Say which joins and leaves this channel shows"),
    ("/notify", "Say which of your friends are online"),
    ("/notify add ...", "Add someone to your friends list"),
    ("/notify remove ...", "Take someone off your friends list"),
    ("/notify list", "Say everyone on your friends list"),
    ("/ignore ...", "Ignore someone: hide everything they send you"),
    ("/ignore", "Say who you ignore"),
    ("/unignore ...", "Stop ignoring someone"),
    ("/version ...", "Ask which client someone uses"),
    ("/ping ...", "Say how long someone takes to answer"),
    ("/time ...", "Ask someone their time"),
    ("/ctcp ...", "Ask someone anything else by CTCP, such as /ctcp bob clientinfo"),
    # Links
    ("/links", "List the links people have posted"),
    ("/copylink", "Copy the newest link"),
    ("/openlink", "Open the newest link in your web browser"),
    # Files and direct chats
    ("/dcc send ...", "Offer someone a file"),
    ("/dcc chat ...", "Offer someone a direct chat"),
    ("/dcc accept", "Take what someone offered you"),
    ("/dcc close ...", "Turn down or stop a file transfer or direct chat"),
    ("/dcc", "List file transfers and direct chats"),
    ("/downloads", "Open the folder received files go in"),
    # Speech
    ("/speech", "Speak new messages, on or off"),
    ("/speakown", "Speak your own messages, on or off"),
    ("/speak next", "Change how much is spoken in this channel: all, mentions, or nothing"),
    # Sounds
    ("/soundpack next", "Change to the next sound pack"),
    ("/soundpack", "List the sound packs"),
    ("/sound join next", "Change the sound for people joining"),
    ("/sound leave next", "Change the sound for people leaving"),
    ("/sound", "Say every sound"),
    ("/soundvolume down", "Make the sound pack quieter"),
    ("/soundvolume up", "Make the sound pack louder"),
    ("/channelsound next", "Change the sounds in this channel: all, quieter, mentions, or none"),
    ("/soundsfolder", "Open the sounds folder"),
    # Servers
    ("/servers", "List your servers"),
    ("/server ...", "Switch to one of your servers"),
    ("/nextserver", "Go to the next server"),
    ("/previousserver", "Go to the previous server"),
    ("/connect ...", "Connect to a server"),
    ("/disconnect ...", "Disconnect from a server"),
    ("/reconnect ...", "Connect to this server again"),
    ("/caps", "Say which IRCv3 abilities the server has switched on"),
    ("/fingerprint", "Say your certificate's fingerprints, and copy one"),
    ("/forgetcertificate", "Forget the server's own certificate remembered for it"),
    ("/servercertificate", "Say the fingerprint of the server's certificate"),
    ("/raw ...", "Send a line to the server as it is"),
    ("/quote ...", "Send a line to the server as it is (the same as /raw)"),
    # Separate windows
    ("/window next", "Go to the next window"),
    ("/window previous", "Go to the previous window"),
    ("/windows", "List the windows"),
    *((f"/window {n}", f"Go to window {n}") for n in range(1, 10)),
    # Scripts
    ("/scripts", "List your scripts"),
    ("/reload", "Load your scripts again"),
    ("/load ...", "Load a script"),
    ("/unload ...", "Unload a script"),
    ("/timers", "List script timers"),
    ("/timers off", "Stop every script timer"),
    ("/scriptraw", "List the scripts you allowed to send raw lines"),
    ("/scriptsfolder", "Open the scripts folder"),
    # The program
    ("/actions", "Find an action by name (this window)"),
    ("/settings", "Open the settings window"),
    ("/keys", "Say your shortcut keys"),
    ("/bind ...", "Give a key a command, such as /bind F2 /join #python"),
    ("/unbind ...", "Put a key back as it came"),
    ("/help", "Say the help"),
    ("/update", "Check whether a new version is out"),
    ("/register", "Register your nickname with NickServ, or the server itself"),
    ("/verify ...", "Finish registering, with the code the server sent"),
    ("/quit", "Quit the program"),
)


@dataclass(frozen=True)
class Action:
    command: str  # what is run, or put in the typing box if it ends in " ..."
    description: str
    key: str = ""  # such as "Ctrl+K", or "" for none

    def describe(self) -> str:
        """How it is read in the list: "Join a channel, Control+Shift+J (/join)"."""
        typed = self.command.removesuffix(FINISH)
        key = f", {spoken_key(self.key)}" if self.key else ""
        return f"{self.description}{key} ({typed})"


def all_actions(
    bindings: tuple[tuple[str, str], ...], repeat_keys: bool = True, window_keys: bool = True
) -> list[Action]:
    """Every action, each with its key. bindings: your own key choices. The repeat
    keys and the keys for separate windows only count when they are on."""
    off = {name for name, on in (("repeat", repeat_keys), ("window", window_keys)) if not on}
    keys: dict[str, str] = {}
    for key, command, group in key_table(bindings):
        if group in off:
            continue
        keys.setdefault(command, key)
    found = [Action(command, description, keys.get(command, "")) for command, description in ACTIONS]
    listed = {command for command, _ in ACTIONS}
    found += [Action(command, "Your key", keys[command]) for command in keys if command not in listed]
    return found


def search(actions: list[Action], text: str) -> list[Action]:
    """The actions with every word of text somewhere in how they are read."""
    words = text.casefold().split()
    return [action for action in actions if all(word in action.describe().casefold() for word in words)]
