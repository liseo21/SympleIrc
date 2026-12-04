# Simple IRC Client: change log

Written 2 December 2026, covering everything from version 1 up to version 19.

This list goes from oldest to newest. Each version says what changed, and whether you have confirmed it working on your own computer. Where it says "not yet confirmed", it passed my tests, but I could not run it on your machine, so only you can say if it really works.

## Versions

Simple IRC Client is an accessible IRC client for Windows, built for NVDA users. It is written in Python, using wxPython so that NVDA can read its controls. It was built in small steps, and each version is a complete file you can run.

### Version 1: a test window

- A window with a list of messages and a box to type in.
- Alt+M goes to the message list, and Alt+T goes to the typing box.
- Anything you typed was added to the list, to prove NVDA could read it and go back over earlier lines.
- No internet connection yet.
- Status: you confirmed it worked, including Tab and Shift+Tab.

### Version 2: connecting to IRC

- Connects to Libera.Chat securely, as the nickname Apple, and joins ##apple-test.
- Shows channel messages, joins, leaves, quits, actions, and notices in the list.
- Answers the server's ping checks so it stays connected.
- If the nickname is taken, tries Apple_ instead.
- Says goodbye to the server when you close the window.
- Status: you confirmed it worked.

### Version 3: speech through NVDA

- Uses the Prism speech library (installed as `prismatoid`) so new messages are spoken by NVDA as they arrive.
- Adds a "Speak new messages" checkbox, reached with Alt+S.
- Your own messages are added to the list but not spoken.
- Your reading place in the list never moves when new lines arrive.
- Status: on your computer it connected but did not speak. The cause was unclear, because this version hid speech errors.

### The speech test program (speech_test.py)

- A small separate program made to find out why version 3 was silent.
- Reports step by step whether the speech library loads and finds NVDA.
- Status: you ran it, and it worked and reported NVDA as the speech backend.

### Version 4: no more silent failures

- The window title now shows the version number, so you can tell which file is running.
- Speech is tested when the program starts, and it says out loud whether speech is ready.
- Speech errors are now shown in the list instead of being hidden.
- Status: you confirmed it worked.

### Version 5: notices and server messages

- Notices from people and services such as NickServ are now spoken. (They were being added silently.)
- Notices from the server itself go in the list but stay quiet, because there is a burst of them when you connect.
- Private messages now say "Private message from".
- The channel topic is spoken when you join.
- Server error replies, such as "No such channel", are now spoken.
- Status: not yet confirmed on your machine.

### Version 6: typed commands

- Added /join, /part, /nick, /msg, /me, /quit, and /help.
- It now keeps track of which channel you are typing to, and notices when your nickname changes.
- Status: not yet confirmed on your machine.

### Version 7: repeating messages

- Control+1 repeats the newest message from someone else, Control+2 the one before, and so on up to Control+9.
- Control+0 repeats the last message that mentioned you, or the last private message.
- These work from anywhere in the window, and even if automatic speech is switched off.
- Status: not yet confirmed on your machine.

### Version 8: the hidden review buffer

- A hidden record of everything the client prints, up to 2,000 lines, which does not touch the visible list.
- Control+Up and Control+Down step back and forward through every line.
- Control+Left and Control+Right step through only messages from other people.
- It says "Oldest" or "End of messages" at the ends.
- Trade-off: Control+Left and Control+Right no longer jump by word in the typing box. Version 9 added a way to switch this off.
- Status: not yet confirmed on your machine.

### Version 9: the settings window

- Control+comma, or Alt then File then Settings, or /settings, opens a settings window.
- Switches for the review buffer, the chat-only arrow keys, and the repeat shortcuts.
- Settings are remembered between sessions. They are saved in a file in the SimpleIRC folder inside AppData, and a damaged file safely falls back to the defaults.
- A menu bar was added for the first time.
- The review buffer keeps recording while switched off, so turning it back on still has your history.
- Status: you confirmed it worked.

### Version 10: channel labels and server settings

- When you are in more than one channel, each message gets the channel name in front, such as "linux, bob: hello".
- An option to always show the channel name, even with one channel.
- New commands: /channel name to switch which channel you type to, and /channels to list your channels.
- The settings window gained Server, Port, Nickname, and Channels to join, with checks on what you type.
- At this stage, those changes only took effect the next time you started the program.
- Status: not yet confirmed on your machine.

### Version 11: automatic reconnecting

- If the connection drops, it reconnects by itself, waiting 5, 10, 20, and up to 60 seconds between tries.
- It rejoins your channels and puts you back in the one you were typing to.
- /reconnect connects again straight away.
- If you type while disconnected, it says so, instead of pretending the message was sent.
- Settings changes now apply immediately: a new nickname is sent at once, channels are joined or left live, and a new server reconnects.
- Bugs found and fixed by my own testing before you saw it: a crash when requesting a reconnect (a timing clash between two parts of the program), the wrong channel being restored after a drop, and the client forgetting its channels after a failed attempt.
- Status: you reported it did not work in a real Wi-Fi test. See version 13.

### Version 12: sounds and quiet mode

- Short tones for each event: a tick for a channel message, two rising notes for a mention, beep-beep-high for a private message, a step up for a join, a step down for a leave, three rising notes for connecting, and three falling notes for disconnecting.
- The sounds are created automatically in a sounds folder inside SimpleIRC. If you put your own WAV files there with the same names, they are never overwritten.
- Two new settings: Play sounds, and Quiet mode. Quiet mode speaks only mentions, private messages, and important notices. Ordinary chat and other people's joins still make their sound but stay silent.
- Status: not yet confirmed on your machine.

### Version 13: noticing a dead connection

- Fixes the problem you reported with reconnecting. When Wi-Fi drops, the connection does not close, it just goes silent, and versions 11 and 12 waited five minutes before noticing. My tests had only used a server that hung up politely, so I missed this.
- Now it checks every 10 seconds, asks the server "are you there?" after 45 quiet seconds, and treats the connection as dead after 90.
- A line in the list gives the reason for a disconnect, such as "no reply from the server for 90 seconds".
- A connection log (connection.log, in the SimpleIRC folder) records every connection attempt, error, and disconnect, so problems can be diagnosed.
- Tested against a server that goes completely silent without closing. A healthy but quiet server is not wrongly dropped.
- Status: not yet confirmed on your machine with a real Wi-Fi drop.

### Version 14: kicks and joining

- When someone else is kicked, it announces who was kicked, by whom, and why.
- When you are kicked, it says so with the falling sound, removes the channel from your list, and moves you to another channel if you were typing there. It does not rejoin by itself.
- If a join fails, it says why in plain words: invite only, banned, wrong key, channel full, and so on.
- Invitations are announced, with a reminder of the /join command.
- New commands: /kick name reason, and /join channel key for channels with a password.
- Status: not yet confirmed on your machine.

### Version 15: mIRC-style extension scripts

- Runs a useful part of the mIRC scripting language from .mrc files in the scripts folder inside SimpleIRC.
- Supported: aliases (your own commands), events (text, action, notice, join, part, kick, invite, quit, nick, connect, disconnect, start, and input), if, elseif, else, while, % variables that are remembered between sessions, about 40 $identifiers, timers, and common commands such as msg, me, notice, join, part, kick, mode, and echo.
- Two additions for screen reader users: `speak` to have NVDA say something, and `splay` to play a sound.
- Safety: there are no commands to run programs or read and write files. Chat text from other people is never run as script. Sending is limited to 8 messages per 5 seconds, and runaway loops are stopped.
- Not supported yet: variable names built with `[ $+ [ ... ] ]`, `goto`, user lists such as `$nick(#chan, 1)`, menus, dialogs, and file commands. Unsupported things are reported with the line number, not silently skipped.
- Commands: /scripts, /load, /unload, /reload. A File menu item opens the scripts folder. A settings checkbox turns scripts off completely.
- A switched-off example.txt is created in the scripts folder. Rename it to example.mrc to try it.
- Found and fixed during testing: switches with numbers, like `set -u60`, were not understood, and indirect variable names failed silently instead of giving an error.
- Status: not yet confirmed on your machine.

### Version 16: the code split into separate files

- The program was one file of about 2,600 lines. It is now 19 smaller files, each with one job, so it is easier to find and change things. A README.txt in the folder lists what each file does.
- Nothing about how the program works changed. The only differences are that speech, sounds, and the window title each now live in their own file.
- The version number is now kept in one place (app_info.py) instead of being typed into the window title by hand.
- It now comes as a folder (in a zip file) instead of a single file. Run it with `python main.py`.
- Your settings, sounds, and scripts are in the same place as before, so nothing needs moving.
- Checked by comparing all 175 functions with the original: none were lost or duplicated, and exactly six differ, which are the speech, sound, and title spots. Then every earlier test was re-run against the new files, and the original and the split version produced identical results.
- Status: not yet confirmed on your machine.

### Version 17: several servers at once

- You can now be connected to more than one IRC server at the same time. Each server has its own nickname, its own channels, its own current channel, and its own automatic reconnecting. A problem with one server never affects another.
- In settings (Control+comma), the four server boxes became a Servers list with Add, Edit, and Remove. Each server has a name, an address, a port, a nickname, the channels to join, and a "connect when the program starts" choice.
- Your old settings carry over: the single server you had becomes the first one in the list, named from its address (irc.oftc.net becomes Oftc).
- Typing and commands such as /join, /part, and /nick go to the server you are on. New commands: `/servers` lists them and whether each is connected, `/server name` switches (the start of the name is enough), `/connect` and `/disconnect` start and stop one, and `/reconnect` applies to the server you are on.
- Control+Page Down and Control+Page Up go to the next and previous server, and say where you are now.
- With more than one server, every message starts with that server's name, for example "Libera, linux, bob: hello". With one server nothing changes, so it sounds exactly as before. Control+1 to 9, the review buffer, and the sounds all work across servers.
- A mention is judged by the nickname you have on the server it came from.
- Changes in settings take effect straight away: a new server connects, a removed one is disconnected with a goodbye, and changing a server's address reconnects it.
- Scripts know which server an event came from. A script's replies go back to that same server, a timer keeps sending to the server it was started on, and there is a new `$network` identifier that gives the server's name. `$me` and `$server` follow the server too.
- The connection log now puts the server's name on every line.
- Under the hood, everything that belongs to one server moved into a new ServerConnection class, so the main window only keeps a list of them. Four new files: server_connection.py, connection_commands.py, servers_support.py, and server_dialog.py. The README lists them.
- Found and fixed during testing: a migrated server was being named after the default server (Libera) instead of its own address.
- Tested against two and then three fake IRC servers at once, covering labels, switching, one server dropping or going silent while another stays healthy, disconnecting and reconnecting, adding and removing servers while running, and scripts and timers across servers. The settings windows and the main window were run through a stand-in for the window system.
- Status: not yet confirmed on your machine. The real window itself could not be run here, so how the new Servers list and Add and Edit windows sound with NVDA is for you to check.

### Version 18: signing in, CTCP replies, and a text fix

This version came from asking why the program does its own networking and not use an existing IRC library. Version 2 chose that because it needed nothing extra to install, but the choice was never put to you, and some things a library would do were missing. This version adds the ones that matter most, and fixes a bug found while looking.

- **Signing in to your account (SASL).** Each server can now have a login name and a password. When it connects, the program signs in first, and only then joins your channels, so channels that need you to be signed in will let you in. A server with no password connects exactly as before.
- If a server offers no sign in, or refuses it, or you type the wrong password, you hear why, and you still connect as a guest. If a server never answers, it gives up after 20 seconds and carries on. It signs in again every time it reconnects.
- The password is stored as plain text in your settings file, the same way mIRC did, and the box in the settings window hides what you type. It is never shown in lists, spoken, written to the connection log, or readable by scripts. Only save it on a computer you trust.
- If you change a password on a server that is connected, you are told it will be used the next time it connects, and you are not disconnected.
- **CTCP replies.** When someone asks which client you use, or pings you, it now answers (version, ping, time, and client details), a few times at most in any ten seconds so nobody can use you to flood a server. These appear quietly in the list, are never spoken, and do not count as chat, so scripts are not triggered by them. Unknown requests, including file offers, are noted and never acted on.
- **Text fix.** A letter with an accent, or an emoji, could be broken into two question-mark symbols if it was split between two network packets. Text is now put back together before it is read. Text from older programs that is not UTF-8 is read correctly too, so "café" no longer arrives with a broken letter.
- Found by testing: the fake-server test for signing in covers a normal server, a server whose capability list arrives in two parts, one with no sign in, one that only offers a kind we cannot do, one that refuses, one that rejects the password, an old server that does not know the command, and a broken server that never answers. It also checks passwords of different lengths, including exactly the length that needs a special extra message.
- Two new files, sasl_login.py and ctcp.py. Existing settings files from versions 16 and 17 load fine.
- Status: not yet confirmed on your machine, and signing in has not been tried against a real server such as Libera.Chat. That is the one to try first.

### Version 19: bringing up, copying and opening links

- Every web address that other people post is now remembered, newest first, up to 200. That covers channel messages, private messages, actions, notices from people, and channel topics. A link that comes up again moves to the top with its newest sender, so the list stays short. Your own messages, server notices, and CTCP requests are not collected.
- **Control+L** opens a Links window. Each entry reads who posted it, where, and when, then the address, for example "bob in #python, 13:59: https://example.com". With several servers, the server's name comes first. The newest is already selected. **Copy link** is the default button, so pressing Enter copies it. There is also an Open in browser button and a Close button.
- **Control+Shift+C** copies the newest link straight away, without opening anything, and says which site it was.
- New commands: `/links` (same as Control+L), `/copylink 2` to copy the second newest, and `/openlink 2` to open it. With no number they use the newest. A bad number says how many links there are.
- Opening a link is always your choice, never automatic. Only ordinary http and https web pages are ever opened. It says which site it is opening, which helps spot a link that is not what it claims to be.
- The link finder handles things that trip simple versions up: a full stop or comma or exclamation mark after a link is not part of it, brackets around a link are left off, but brackets that are part of the address (such as a Wikipedia page) are kept, bold and colour codes are ignored, and addresses starting www. get https:// added. Email addresses, file names, and ftp, file, and javascript addresses are not treated as links.
- Tested with 24 tricky links, links from real servers, the clipboard being busy, the copy and open commands, and the Links window run through a stand-in for the window system.
- Known limits: a link needs to start with http://, https://, or www. A bare address like example.com is not recognised, because that would catch ordinary words. The list is only kept while the program is running. The real clipboard and the real window could not be tried here, so those are for you to check.
- Status: not yet confirmed on your machine.

## Where things stand

- **Confirmed by you:** versions 1, 2, 4, and 9.
- **Reported broken:** version 11's reconnecting, which version 13 was written to fix.
- **Everything else** passed my own tests but is not yet confirmed on your machine. Version 16 behaves identically to version 15 in every test I could run, and with a single server version 17 does too.
- **All network testing so far used a fake IRC server that I built.** None of it has been checked against the real Libera.Chat, so the first real-world runs may still find problems.
- **Sounds, speech, and keyboard shortcuts** can only be checked by you, since I cannot hear them or press the keys.

## Quick reference for version 19

### Keys

- Alt+M: message list. Alt+T: typing box. Alt+S: speak new messages on or off.
- Control+1 to 9: repeat the latest messages. Control+0: repeat the last mention.
- Control+Up and Control+Down: step through everything printed.
- Control+Left and Control+Right: step through messages from other people only.
- Control+comma: settings.
- Control+L: list of links. Control+Shift+C: copy the newest link.
- Control+Page Down and Control+Page Up: next and previous server.

### Commands

- /join channel [key], /part, /channel name, /channels
- /nick name, /msg name text, /me action, /kick name reason
- /reconnect, /quit, /settings, /help
- /servers, /server name, /connect [name], /disconnect [name]
- /links, /copylink [n], /openlink [n]
- /scripts, /load name, /unload name, /reload

### Files, all inside the SimpleIRC folder in AppData (not the program folder)

- settings.json: your settings, including your list of servers
- connection.log: what happened on the network
- sounds: the sound files, which you can replace
- scripts: your .mrc scripts, plus example.txt
- script_vars.json: variables remembered by scripts
