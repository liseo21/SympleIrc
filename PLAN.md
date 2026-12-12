# Plan: from 2.0 to a complete, simple IRC client (3.0)

Written 6 December 2026, after every version up to 2.0 was confirmed. Simple IRC Client already does the everyday things well: talking, many servers, speech you can tune, sounds, links, logs, friends, DCC, scripts and an installer. What follows fills in what people expect from a full IRC client, while keeping it easy: each addition should make the program simpler to use, not only bigger.

Twelve versions, in the order I would make them, and then 3.0. Each is made, tested and committed the same way as before, with a checklist in CHANGELOG.md for you to try with NVDA and "mark as past".

The same rules hold for every version:

- **Hotkeys over typing**: everything common gets a key.
- **Every key has a command**, enforced by test_keys.
- **New behaviour is off by default**, unless it only adds something that did nothing before.
- **Safety first**: nothing from a server or another person can make the program open, run or send anything on its own.
- **No new dependencies** unless a version says otherwise and you agree first.

Keys proposed below are free today: Control+K, Control+M, Control+E, Control+R, Control+I, Control+G and Control+B. F2 and Control+Shift+Z stay free for your own /bind choices.

---

## Version 2.1: find any action by name (Control+K)

**Done**, 6 December 2026, and confirmed by you with NVDA. Also in the File menu, and each action is read with the command to type as well as its key, so the list teaches both.

**Why first:** the program has about 70 keys and 50 commands. Nobody remembers them all, and the help is one long paragraph. This makes everything findable, and teaches the keys as you go.

**What you get:** Control+K, or /actions, opens a search box with a list below it. Type a few letters, such as "vol", and the list narrows to "Make the sound pack louder, Control+F8" and "Make the sound pack quieter, Control+F7". Enter does it. Every action is there, each with its key read after its name, and with your own /bind keys too.

**How:** a new `ui/actions_dialog.py`, and a short description for every command, kept beside the command list. A test makes sure no command is missing one. F1 stays the spoken help, and its last sentence points to Control+K.

**Your checklist:** Control+K, type "join", hear the join actions, Enter on one.

---

## Version 2.2: choosing a network, and a friendlier first start

**Done**, 6 December 2026, and confirmed by you with NVDA. Six networks, not nine: EFnet, IRCnet, Undernet and QuakeNet cannot be reached with a checked secure connection. Registering is in the File menu rather than on the server's window, as it needs the connection.

**What you get:**
- **The first start** asks your nickname as now, then offers a list of well-known networks instead of always using Libera: Libera.Chat, OFTC, EFnet, IRCnet, Rizon, DALnet, Undernet, QuakeNet and hackint, each said with a few words about it. Then it offers a channel to start in (#libera on Libera, for example), or none.
- **The Servers tab** gets "Add from the list of networks...", so nobody has to know addresses and ports. Secure connections (TLS) are used wherever the network offers them.
- **Registering your nickname**: /register, or a button on the server's window, explains what registering is, then asks for an email address and a password, and sends them to NickServ for you. The password is kept as a saved password is today (locked), so signing in afterwards just works.

**Needs care:** network addresses change now and then, so the list is one small file in the program, easy to update.

**Your checklist:** a fresh start with no settings (I make a throwaway one for you): choose OFTC, and you are connected there.

---

## Version 2.3: when your nickname is taken, and commands on connect

**Done**, 6 December 2026, and confirmed by you with NVDA. Asking NickServ for your nickname back is a checkbox, off at first. A channel password is offered for saving with a question once you are in the channel.

**What you get:**
- **Second-choice nicknames** on each server, such as Apple_ and Apple2. Used one after another if your nickname is in use. If you sign in with a password and someone has your nickname, the program asks NickServ to give it back (REGAIN), and says so.
- **Channel keys**: a channel that needs a password is written "#secret key" in the server's channel list, and joining with /join #secret key remembers it if you say so.
- **Commands after connecting**, for each server: a box on the server's window for lines such as /msg ChanServ invite #private, sent in order once you are signed in, before the channels are joined. Nothing in them is ever run from a server or another person.

**Your checklist:** connect twice to the same network with the same nickname: the second one becomes Apple_ and says so.

---

## Version 2.4: who someone is (Control+I)

**Done**, 6 December 2026, and confirmed by you with NVDA. Control+I always opens the window; /whois and Control+Shift+W only do if you tick the new setting on the Window tab (off at first). Away from the people list, Control+I asks for the nickname in a small box.

**What you get:** Control+I on a name in the people list, or Control+Shift+W and a name, opens a small window instead of lines in the messages: nickname, real name, the account they are signed in with, the channels you share, how long they have been idle, whether they are away and why, and whether their connection is secure. Each is one line in a list, read one at a time. Buttons: Talk privately, Ask their client (CTCP version), Add as a friend, Ignore. Escape closes it.

**Your checklist:** Control+I on someone in a busy channel, arrow through, then Talk privately.

---

## Version 2.5: what you missed (Control+M)

**Done**, 6 December 2026, and confirmed by you with NVDA. The summary when you come back is a setting on the Away tab, off at first. Also in the File menu.

**What you get:**
- **Control+M, or /missed,** opens every mention and private message since the program started, newest first, each read as "bob in #python, 3 minutes ago: Apple, are you there?". Enter goes to that place, and to that line. Alt+C clears the list.
- **Coming back:** when auto-away or /back marks you back, NVDA says "While you were away: 3 mentions and 2 private messages. Control M to read them."

**Your checklist:** have someone mention you while you are away, come back, hear the summary, Control+M, Enter.

---

## Version 2.6: busy channels made calm (Control+E)

**Done**, 6 December 2026, and confirmed by you with NVDA. Netsplits are one line only in channels on recent or none, so "all" stays exactly as before. Joins and leaves were never in the chat logs, and still are not.

**What you get:** in a big channel, most lines are people joining, leaving and changing nicknames. For each channel, Control+E, or /channelnoise, goes through:
- **show all** (as now);
- **only people who talked recently** (in the last 10 minutes), the way HexChat's smart filter does;
- **none**: joins, leaves and nickname changes are hidden.

And whatever the choice, a **netsplit** (a server dropping, and dozens leaving at once) becomes one line, "Netsplit: 43 people left", and their coming back another. Hidden lines are still in the review buffer and the chat logs.

**Your checklist:** a busy channel on Libera, Control+E until "only people who talked recently", and the joins stop.

---

## Version 2.7: sending safely: long messages and pasted lines

**Done**, 6 December 2026, and confirmed by you with NVDA. Both new settings are off at first. Control+Enter keeps a line rather than putting a new line in the box, and IRCv3 multiline is left for later: lines always go as separate messages.

**What you get:**
- **Long messages** are split at a space before the server's limit, instead of being cut off, and NVDA says "Sent in 3 parts".
- **Pasting several lines** into the typing box asks first: "Send 12 lines to #python?", with Send, Send as one line, and Cancel. They go out at a pace that does not get you thrown off for flooding (send_pacer.py already does this).
- **Control+Enter** puts a new line in what you are typing, for a message of several lines on purpose. On servers that offer IRCv3 multiline, it is sent as one message; elsewhere, as separate lines.

**Your checklist:** paste three lines into the typing box and hear the question; type a very long message and hear "sent in 2 parts".

---

## Version 2.8: tools for channel operators (Control+R)

**Done**, 6 December 2026, and confirmed by you with NVDA. The people menu's operator choices stay as they were, shown to everyone, unless you tick the new setting to show them only where you are an operator. The new Kick with a reason and Ban ask first; the old Kick does not.

**What you get:** Control+R, or /channelsettings, opens a window for the channel you are in:
- **The topic**, in a box you can change if you are allowed to.
- **The modes** as checkboxes: invite only, moderated, no messages from outside, only operators change the topic, secret, a key and a limit on people.
- **The ban list**, the exceptions and the invite list, with Remove buttons.

The people list's menu gets Make operator, Give voice, Kick, and Ban, each only when you are an operator there. Ban and Kick ask first, and Kick asks the reason. Nothing changes until you press OK, and each change is sent as the MODE line /mode would send.

**Your checklist:** in a channel of your own (join #apple-test-yourname to make one), Control+R, tick moderated, OK, and hear the mode change.

---

## Version 2.9: bouncers (ZNC and soju)

**Done**, 6 December 2026, and confirmed by you with NVDA. All of it is behind one setting, off at first. soju's networks are added with /bouncer add rather than appearing by themselves. Also fixed shortcut keys that could stop working after many windows.

**Why:** many people stay connected all the time through a bouncer, and read what they missed when they come back.

**What you get:**
- **The messages a bouncer plays back** when you connect are shown as history, not spoken one by one: "112 messages played back in #python", then F9 and the review keys read them.
- **soju's network list** (IRCv3 bouncer-networks): each network on the bouncer appears as a server of its own, connected through the one bouncer.
- **ZNC's *status** answers are said as server messages, not as a private conversation.

**Needs you:** a bouncer to try it with. I test against a pretend one.

---

## Version 2.10: take your settings with you

**Done**, 6 December 2026, and confirmed by you with NVDA. Also /backup and /restore, so the buttons have commands too. A server in both keeps the password saved now.

**What you get:**
- **Back up and restore**: on the Servers tab, "Back up my settings..." makes one zip file of your settings, sounds, scripts and spelling words (chat logs if you tick them). "Restore..." puts one back, after asking. Saved passwords are locked to your Windows account, so they are left out, and the backup says so.
- **Portable mode**: an empty file called portable.txt beside SimpleIRC.exe (from the zip) keeps everything in a SimpleIRC-data folder beside it, for running from a USB stick. The installer never does this.

**Your checklist:** back up, change a setting, restore, and it is back.

---

## Version 2.11: other screen readers, and braille

**Done**, 6 December 2026, and confirmed by you with NVDA, braille included (8 December 2026). ZoomText and System Access are offered too. Braille is off at first, so nothing changes until you tick it. JAWS still needs someone who has it.

**Why:** the speech library already knows JAWS, Narrator, ZoomText, System Access and the Windows voices (SAPI and OneCore), not only NVDA. Today the program uses whichever it finds.

**What you get:**
- **On the Speech tab, "Speak with"**: automatic (as now), NVDA, JAWS, Narrator or a Windows voice. With a Windows voice, its speed and the voice itself can be chosen there too.
- **Braille:** where the screen reader supports it, new messages also go to the braille display, with a checkbox to switch that off.

**Needs you, or a friend:** I cannot run JAWS here. NVDA and the Windows voices I can test; JAWS needs someone who has it.

---

## Version 2.12: reading colours and formatting (Control+G and Control+B)

**Done**, 6 December 2026, and confirmed by you with NVDA. Formatting is said in square brackets, such as [bold: important], only with the new Speech tab setting ticked.

**What you get:**
- **Reading:** IRC messages can be bold, coloured or underlined. Today all of it is taken out. A choice on the Speech tab says it where it matters, such as "bold: important", or leaves it out (as now).
- **Writing:** in the typing box, Control+B starts or ends bold, and Control+G opens a short list of colours to choose from. Each is said as you put it in, and other people see the formatting.

**Your checklist:** Control+B, type a word, Control+B, Enter, and someone with HexChat sees it bold.

---

## Version 3.0: a complete simple IRC client

**Done**, 6 December 2026, and confirmed by you with NVDA. The guide starts with four lessons; the review found nine smaller problems, all fixed. Not signed (no certificate) and no update address yet.

**What you get:** everything above, installed by the installer, and:
- **A new user guide** written as a tutorial first: "Your first five minutes", "Talking to someone privately", "Finding channels", "Making it quieter". The reference parts stay after it.
- **A fresh review** of all the code by a separate reviewer for safety and mistakes, as before release 1.0, with everything it finds fixed first.
- **Signing**, if you have a certificate by then, so Windows no longer warns about the installer.
- **The update check**, switched on, if there is an address for it by then.

**Your checklist:** a fresh install on a computer that has never had the program, following only the new guide.

---

## Version 3.1: the update check asks GitHub

**Done**, 7 December 2026, and confirmed by you with NVDA. The program is now on GitHub, so the update check has somewhere to ask. Each release on GitHub carries a small file, latest-version.txt, holding just its version number. The update check asks for that file from the newest release, once a day, only if you switch on "Tell me when a new version is out" (off at first). /update asks straight away. It never downloads the program; it says the address of the release page, for you to open.

**Your checklist:** Alt+N on the Privacy tab is there and off at first; /update says you have the newest version.

---

## Version 3.2: two safety choices for each server

**Done**, 8 December 2026, and confirmed by you with NVDA. You asked for IRC libraries with good security and privacy. None was worth adding: this program already does what they do, and the encryption add-ons are not shared standards. So two features were built in instead, using only Python's own tools. STS was left out: it upgrades unprotected connections, and this program never makes any.

**What you get**, in each server's window, both off at first:
- **Sign in without sending my password (Alt+H):** SCRAM, where the server offers it. The program and the server each prove they know the password, but it is never sent. If the server cannot prove it, signing in stops and nothing is sent. Without SCRAM, it signs in the usual way and says so.
- **Accept this server's own certificate (Alt+A):** for servers whose certificate nobody vouches for. Remembered the first time; refused if it ever changes. /forgetcertificate forgets it.

**Your checklist:** on Libera, with your password saved, tick Alt+H and connect: it says signed in without sending your password. Alt+A is there and off.

## Version 3.3: three more safety choices

**Done**, 8 December 2026, and confirmed by you with NVDA. You chose three of my security suggestions. The libraries needed no update: wxPython and the speech library are the newest, and Python's secure connections are up to date.

**What you get:**
- **Lock commands and channel passwords (Privacy tab, Alt+O),** off at first. Windows locks each server's commands sent after connecting, and its channels if one has a password, as it already does server passwords. A backup leaves them out.
- **/servercertificate** says the whole fingerprint of the server's certificate, and whether an authority vouches for it. In /help and Control+K.
- **A checksums file with each release,** so people can check the installer is the real one. The user guide says how.

**Your checklist:** in the CHANGELOG, version 3.3.

## Version 3.4: long and pasted messages as one message

**Done**, 8 December 2026, and confirmed by you with NVDA. Version 2.7 left IRCv3 multiline for later.

**What you get:** "Send long and pasted messages as one message, on servers that offer it" (Window tab, Alt+M), off at first. A long message, pasted lines and lines kept with Control+Enter go out as one message where the server offers multiline, and other people's messages of several lines come in as one. Elsewhere, everything works as before.

**Your checklist:** in the CHANGELOG, version 3.4.

## Versions 3.5 to 3.7: replying, deleting and reacting

**Done**, 8 December 2026, as one release (3.7), and confirmed by you with NVDA. You asked for replies, typing notices, deleting and reactions; typing notices were already there, from version 42.

**What you get:** three boxes on the Window tab, each off at first, for servers that give messages IDs (IRCv3).
- 3.5, replies (Alt+R): a reply says whose message it answers, and F2 or /reply replies to the message you are on, or the newest one where you are typing.
- 3.6, deleting (Alt+D): Control+Shift+Delete or /deletemessage deletes your message after asking, and a message someone deletes is replaced by "bob deleted this message".
- 3.7, reactions (Alt+A): someone reacting is said, and Shift+F2 or /react offers reactions to choose from.
In the message list, the Applications key gives a menu of the three.

**Your checklists:** in the CHANGELOG, versions 3.5, 3.6 and 3.7.

## Versions 3.8 to 3.11: more for replies and reactions

**Done**, 8 December 2026, as one release (3.11), and confirmed by you with NVDA on 9 December 2026. You asked for all four ideas.

**What you get:** each off at first, or silent until you choose it.
- 3.8: "Replies and reactions to my messages count as mentions" (Speech tab, Alt+R).
- 3.9: sounds for someone replying or reacting to your message (Sounds tab, reply.wav and reaction.wav).
- 3.10: Control+F2 or /thread, a message and its replies in a window, to reply from.
- 3.11: reacting again with the same reaction takes it back, as does /unreact.

**Your checklists:** in the CHANGELOG, versions 3.8 to 3.11.

---

## Versions 3.12 to 3.14: server notes, channel renames, saved messages

**Done**, 9 December 2026, as one release (3.14), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.12: "Say the server's warnings and notes" (Window tab, Alt+S). Some servers send short lines saying something failed, or a warning or note (IRCv3 FAIL, WARN and NOTE). They are hidden now; with the box ticked, they are shown and spoken.
- 3.13: "Follow a channel when the server renames it" (Window tab, Alt+L). When a server renames a channel you are in, it keeps its window, people, unread messages and your choices for it, and you hear the new name. Your saved channels for the server get the new name too. Off, the server makes it look like you left the old channel and joined the new one, as before.
- 3.14: Control+F11, or /savemessage, saves the message you are on in the message list (or the newest one) to a list kept between visits. Shift+F11, or /saved, opens that list, to read, copy (Alt+C) or remove (Alt+R or Delete). It is also in the message list's Applications key menu. Nothing changes until you press the key, so it needs no setting.

**Also fixed:** a deleted message was changed in the window from the network's thread instead of the window's own one, which could rarely upset the window. It now waits its turn, like every other line.

**Your checklists:** in the CHANGELOG, versions 3.12 to 3.14.

---

## Versions 3.15 to 3.18: registering, real names, accounts and profiles

**Done**, 9 December 2026, as one release (3.18), and confirmed by you with NVDA. You asked for all four ideas. Each is off at first, and works only on servers that offer it (IRCv3).

**What you get:**
- 3.15: "Register nicknames the server's own way" (Window tab, Alt+G). /register asks the server itself, where it can, instead of NickServ; /verify and the code finishes.
- 3.16: "Let me change my real name" (Window tab, Alt+N). /setname changes it while connected, and you hear when others change theirs.
- 3.17: "Say when people sign in to or out of their accounts" (Speech tab, Alt+G) and "Say when someone invites another person to a channel you are in" (Speech tab, Alt+I).
- 3.18: "Show people's profiles" (Window tab, Alt+P). Control+F12, or /profile, says someone's pronouns, status, display name and homepage; /myprofile says or sets yours.

**Your checklists:** in the CHANGELOG, versions 3.15 to 3.18.

---

## Versions 3.19 to 3.21: bots, channel context, notes on saved messages

**Done**, 9 December 2026, as one release (3.21), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.19: "Say (bot) after a bot's name" (Speech tab, Alt+O), off at first. Bots' messages say "(bot)", and the people list says "bot", on servers that mark them (IRCv3).
- 3.20: "Say which channel a private message is about" (Speech tab, Alt+U), off at first: "Private message from bob, about #python", when the sender's program says (IRCv3).
- 3.21: in Shift+F11's saved messages, Note (Alt+N) adds your own note to one, and Find (Alt+F) shows only the ones with the words you type.

**Your checklists:** in the CHANGELOG, versions 3.19 to 3.21.

---

## Versions 3.22 to 3.24: words said another way, reminders, channel mention words

**Done**, 9 December 2026, as one release (3.24), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.22: words and names said another way, on the Speech tab (Alt+Y) or with /sayas, such as "ty = thank you". Only speech changes.
- 3.23: /remind 10m words reminds you then; /later 5m message sends it then, where you are now; /reminders lists and cancels them.
- 3.24: Control+Shift+F6, or /channelwords, adds words that count as mentions only in the channel you are in.

**Your checklists:** in the CHANGELOG, versions 3.22 to 3.24.

---

## Versions 3.25 to 3.27: kept reminders, reminders at a time and repeating, half-typed text

**Done**, 9 December 2026, as one release (3.27), and confirmed by you with NVDA. You asked for all three ideas. The two new settings are off at first.

**What you get:**
- 3.25: "Keep reminders and messages for later saved when the program closes" (Window tab, Alt+V). Missed reminders are said on starting; missed messages are not sent late.
- 3.26: /remind at 15:30 words, /remind every 1h words, and /later at 9:00 message.
- 3.27: "Keep half-typed text for each channel" (Window tab, Alt+X).

**Your checklists:** in the CHANGELOG, versions 3.25 to 3.27.

---

## Versions 3.28 to 3.30: /tell, a voice for one channel, exporting saved messages

**Done**, 9 December 2026, as one release (3.30), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.28: Control+Shift+F8, or /tell bob and a message: sent to bob when they are next seen.
- 3.29: Control+Shift+F7, or /channelvoice: a Windows voice and speed of its own for one channel.
- 3.30: Export (Alt+X) in the saved messages, or /exportsaved: a text file of them, with notes.

**Your checklists:** in the CHANGELOG, versions 3.28 to 3.30.

---

## Versions 3.31 to 3.33: /answer, /peek, and /tell kept when closing

**Done**, 9 December 2026, as one release (3.33), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.31: Control+Shift+F9, or /answer and words: to whoever last sent you a private message, from anywhere.
- 3.32: Control+Shift+F12, or /peek and a channel: its last 3 messages, without going there.
- 3.33: /tell messages kept when the program closes, with the Window tab's Alt+V ticked.

**Your checklists:** in the CHANGELOG, versions 3.31 to 3.33.

---

## Versions 3.34 to 3.36: the away reply, saved phrases, quiet hours

**Done**, 9 December 2026, as one release (3.36), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.34: "While I am away, answer each private message once with my away message" (Away tab, Alt+R).
- 3.35: /phrase add, and Alt+Shift+1 to 9 to put a phrase in the typing box.
- 3.36: /quiethours 22:00 7:00: quiet by itself between those times.

**Your checklists:** in the CHANGELOG, versions 3.34 to 3.36.

---

## Versions 3.37 to 3.39: hushing someone, people on joining, the topic on moving

**Done**, 9 December 2026, as one release (3.39), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.37: /hush bob: shown, but not spoken. /unhush bob undoes it.
- 3.38: "Say how many people are in a channel when I join it" (Speech tab, Alt+J).
- 3.39: "Say a channel's topic when I move to it" (Speech tab, Alt+M).

**Your checklists:** in the CHANGELOG, versions 3.37 to 3.39.

---

## Versions 3.40 to 3.42: less of long messages, a sound for one person, link titles

**Done**, 9 December 2026, as one release (3.42), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.40: /speakwords 40: at most 40 words of a new message said.
- 3.41: /personsound bob join: a sound of bob's own.
- 3.42: "Say the title of web pages people link to" (Privacy tab, Alt+W).

**Your checklists:** in the CHANGELOG, versions 3.40 to 3.42.

---

## Versions 3.43 to 3.45: /last, /hidewords, /channelnote

**Done**, 9 December 2026, as one release (3.45), and confirmed by you with NVDA. You asked for all three ideas. None changes anything until you use it.

**What you get:**
- 3.43: /last bob: what bob last said, where, and how long ago.
- 3.44: /hidewords spoiler, crypto: channel messages with those words hidden.
- 3.45: /channelnote and words: your note for a channel, said when you go there.

**Your checklists:** in the CHANGELOG, versions 3.43 to 3.45.

---

## Versions 3.46 and 3.47: /seen and /stats, and the test that failed now and then

**Done**, 9 December 2026, as one release (3.47), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.46: /seen bob: when bob was last around, and what they did.
- 3.47: /stats: how busy the channel you are in has been.

**Your checklists:** in the CHANGELOG, versions 3.46 and 3.47.

---

## Versions 3.48 to 3.50: /snooze, typing history for each channel, /length

**Done**, 9 December 2026, as one release (3.50), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.48: /snooze 30m: only mentions spoken in a channel for a while.
- 3.49: a Keys tab setting: Up and Down bring back only what you typed in that channel.
- 3.50: Alt+Shift+L or /length: how long the message you are typing is.

**Your checklists:** in the CHANGELOG, versions 3.48 to 3.50.

---

## Versions 3.51 to 3.53: /fix, /active, /cite

**Done**, 9 December 2026, as one release (3.53), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.51: /fix teh the: a word corrected in what you just sent.
- 3.52: /active: who has spoken in the channel lately.
- 3.53: Alt+Shift+Q or /cite: the message you are on, in quotes, in the typing box.

**Your checklists:** in the CHANGELOG, versions 3.51 to 3.53.

---

## Versions 3.54 to 3.56: /where, /oldtopic, favourite channels

**Done**, 9 December 2026, as one release (3.56), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.54: Alt+Shift+W or /where: where you are, and your choices for it.
- 3.55: /oldtopic: the topic before it last changed.
- 3.56: /pin, /unpin, /pinned, and Alt+Shift+P to go from one favourite to the next.

**Your checklists:** in the CHANGELOG, versions 3.54 to 3.56.

---

## Versions 3.57 to 3.59: /lag, /calc, /roll and /pick

**Done**, 9 December 2026, as one release (3.59), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.57: /lag: how long the server takes to answer.
- 3.58: /calc 12*7+3: the answer to a sum.
- 3.59: /roll 2d6 and /pick a, b or c; add send to send the result.

**Your checklists:** in the CHANGELOG, versions 3.57 to 3.59.

---

## Versions 3.60 to 3.62: /typing, /faster and /slower, /catchup

**Done**, 9 December 2026, as one release (3.62), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.60: /typing: who is typing where you are.
- 3.61: Alt+Shift+F and Alt+Shift+S, or /faster and /slower: the program's own voice faster or slower.
- 3.62: /catchup: what was said in a channel while you were away.

**Your checklists:** in the CHANGELOG, versions 3.60 to 3.62.

---

## Versions 3.63 to 3.65: /snoozeall, /from, /copylast

**Done**, 9 December 2026, as one release (3.65), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.63: /snoozeall 30m: every channel snoozed at once.
- 3.64: /from bob: bob's last messages where you are.
- 3.65: Alt+Shift+C or /copylast: the newest messages copied.

**Your checklists:** in the CHANGELOG, versions 3.63 to 3.65.

---

## Versions 3.66 to 3.68: /letters, /ignore for a while, /joined

**Done**, 9 December 2026, as one release (3.68), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.66: /letters bob_99: a name spelt letter by letter.
- 3.67: /ignore bob 1h: someone ignored for a while.
- 3.68: /joined: who came and went in the channel lately.

**Your checklists:** in the CHANGELOG, versions 3.66 to 3.68.

---

## Versions 3.69 to 3.71: /busiest, /whoami, /nicks

**Done**, 9 December 2026, as one release (3.71), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.69: /busiest: which channels are busiest now.
- 3.70: /whoami: your nickname, server, away and channels.
- 3.71: /nicks bob: the nicknames bob has used.

**Your checklists:** in the CHANGELOG, versions 3.69 to 3.71.

---

## Versions 3.72 to 3.74: /mentioned, /awaylist, /uptime

**Done**, 9 December 2026, as one release (3.74), and confirmed by you with NVDA. You asked for all three ideas. Nothing changes until you use it.

**What you get:**
- 3.72: Alt+Shift+M or /mentioned: an answer started to whoever last mentioned you.
- 3.73: /awaylist: who in the channel is away.
- 3.74: /uptime: how long the program and servers have run.

**Your checklists:** in the CHANGELOG, versions 3.72 to 3.74.

---

## Version 3.75: Alt+Shift arrows for chat, and a /me sound

**Done**, 10 December 2026, and confirmed by you with NVDA. You asked for both.

**What you get:**
- Stepping through chat moved from Control+Left and Right to Alt+Shift+Left and Right, so Control+Left and Right jump by word again.
- A sound for /me actions, played once you choose it (Sounds tab, or /sound me standard).

**Your checklist:** in the CHANGELOG, version 3.75.

---

## Versions 3.76 to 3.78: /me without the star, Tab for commands, /readall

**Done**, 10 December 2026, as one release (3.78), and confirmed by you with NVDA. You asked for all three ideas. The two settings are off at first.

**What you get:**
- 3.76: a Speech tab setting to say /me actions without the star.
- 3.77: a Keys tab setting so Tab finishes commands, such as /jo to /join.
- 3.78: Alt+Shift+R or /readall: every channel marked read.

**Your checklists:** in the CHANGELOG, versions 3.76 to 3.78.

---

## Versions 3.79 and 3.80: /back, and long runs said shorter

**Done**, 10 December 2026, as one release (3.80), and confirmed by you with NVDA. You asked for three ideas; the third, asking before a big paste, was already there (the paste setting on the Window tab). The new setting is off at first.

**What you get:**
- 3.79: Alt+Shift+B or /back: the channel you were in before.
- 3.80: a Speech tab setting to say "loooool" as "lool".

**Your checklists:** in the CHANGELOG, versions 3.79 and 3.80.

---

## Versions 3.81 to 3.83: /topicwho, /count and /stopwatch

**Done**, 10 December 2026, as one release (3.83), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.81: /topicwho: who set the topic, and how long ago.
- 3.82: /count and a word: how often it came up, and who said it most.
- 3.83: /stopwatch, and /stopwatch stop.

**Your checklists:** in the CHANGELOG, versions 3.81 to 3.83.

---

## Versions 3.84 to 3.86: /clock, /rejoin and /ops

**Done**, 10 December 2026, as one release (3.86), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.84: Alt+Shift+T or /clock: the time and date.
- 3.85: /rejoin: leave the channel and join it again.
- 3.86: /ops: who the channel's operators are.

**Your checklists:** in the CHANGELOG, versions 3.84 to 3.86.

---

## Versions 3.87 and 3.88: /random and /soundsoff

**Done**, 10 December 2026, as one release (3.88), and confirmed by you with NVDA. You asked for three ideas; the first, notes for a channel, was already there (/channelnote).

**What you get:**
- 3.87: /random: someone in the channel picked by chance.
- 3.88: Alt+Shift+O or /soundsoff: sounds off for a while.

**Your checklists:** in the CHANGELOG, versions 3.87 and 3.88.

---

## Versions 3.89 to 3.91: /closeall, /topwords and /clear

**Done**, 10 December 2026, as one release (3.91), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.89: /closeall: every private conversation closed.
- 3.90: /topwords: the words used most in a channel.
- 3.91: /clear: the message list emptied; logs kept.

**Your checklists:** in the CHANGELOG, versions 3.89 to 3.91.

---

## Versions 3.92 to 3.94: /waitfor, /created and /whosaid

**Done**, 10 December 2026, as one release (3.94), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.92: /waitfor: told when someone next speaks.
- 3.93: /created: when the channel was made.
- 3.94: /whosaid: who last said a word.

**Your checklists:** in the CHANGELOG, versions 3.92 to 3.94.

---

## Versions 3.95 to 3.97: /sayagain, /awayfor and /lastprivate

**Done**, 10 December 2026, as one release (3.97), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 3.95: Alt+Shift+A or /sayagain: the last thing said, again.
- 3.96: /awayfor: away, and back by yourself.
- 3.97: /lastprivate: your last private message.

**Your checklists:** in the CHANGELOG, versions 3.95 to 3.97.

---

## Version 3.98: /quietest

**Done**, 10 December 2026, as one release (3.98), and confirmed by you with NVDA. You asked for all three ideas; /lastjoin and /lastleft were already covered by /joined, so only /quietest is built.

**What you get:**
- 3.98: /quietest: your channels, quiet longest first.

**Your checklists:** in the CHANGELOG, version 3.98.

---

## Version 3.99: now playing

**Done**, 10 December 2026, as one release (3.99), and confirmed by you with NVDA. You asked for a now playing from YouTube, Spotify, Apple Music, iTunes and others.

**What you get:**
- 3.99: /nowplaying or /np shares what is playing; Alt+Shift+N or /nowplaying me just tells you.

**Your checklists:** in the CHANGELOG, version 3.99.

---

## Versions 4.0 to 4.2: your own now playing words, song changes and /media

**Done**, 10 December 2026, as one release (4.2), and confirmed by you with NVDA. You asked for all three ideas. After 3.99 the numbers go on from 4.0.

**What you get:**
- 4.0: /nowplaying words: your own words instead of "is listening to".
- 4.1: "Tell me when the song playing changes", on the Notifications tab, off at first.
- 4.2: Alt+Shift+K, Page Down and Page Up, or /media pause, next and back: control your player.

**Your checklists:** in the CHANGELOG, versions 4.0 to 4.2.

---

## Versions 4.3 to 4.5: /songs, shuffle and repeat, and /until

**Done**, 10 December 2026, as one release (4.5), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.3: /songs: the last 10 songs heard.
- 4.4: /media shuffle and /media repeat.
- 4.5: /until 17:00: how long until a time.

**Your checklists:** in the CHANGELOG, versions 4.3 to 4.5.

---

## Versions 4.6 to 4.8: /media where, forward and rewind, and /todo

**Done**, 10 December 2026, as one release (4.8), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.6: /media where: how far through the song or video.
- 4.7: /media forward and /media rewind: jump ahead or back.
- 4.8: /todo: your own to-do list.

**Your checklists:** in the CHANGELOG, versions 4.6 to 4.8.

---

## Versions 4.9 to 4.11: two keys, a sleep timer, and /convert

**Done**, 10 December 2026, as one release (4.11), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.9: Alt+Shift+D reads your to-do list; Alt+Shift+I says where in the song.
- 4.10: /media sleep 30m: pauses your player after a while.
- 4.11: /convert 5 km to miles: units, with no internet.

**Your checklists:** in the CHANGELOG, versions 4.9 to 4.11.

---

## Versions 4.12 to 4.14: /battery, /volume and /slap

**Done**, 10 December 2026, as one release (4.14), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.12: /battery: the battery level, and whether it charges.
- 4.13: /volume: the computer's own volume, and mute.
- 4.14: /slap: the large trout, or your own words.

**Your checklists:** in the CHANGELOG, versions 4.12 to 4.14.

---

## Versions 4.15 to 4.17: /pc, /flip and /wifi

**Done**, 10 December 2026, as one release (4.17), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.15: /pc: how long the computer has been on, memory, and free space.
- 4.16: /flip: heads or tails; /flip send shares it.
- 4.17: /wifi: your Wi-Fi network and its signal.

**Your checklists:** in the CHANGELOG, versions 4.15 to 4.17.

---

## Versions 4.18 to 4.20: the time every hour, /days and /pomodoro

**Done**, 10 December 2026, as one release (4.20), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.18: "Say the time every hour", on the Notifications tab, off at first.
- 4.19: /days 25 dec: days until a date.
- 4.20: /pomodoro: a focus timer.

**Your checklists:** in the CHANGELOG, versions 4.18 to 4.20.

---

## Version 4.21: /breathe

**Done**, 10 December 2026, and confirmed by you with NVDA. You picked the third idea.

**What you get:** /breathe, a calm breathing guide: in, hold and out, 4 seconds each, for a minute; /breathe 3 for longer, /breathe stop to end it.

**Your checklist:** in the CHANGELOG, version 4.21.

---

## Versions 4.22 to 4.24: /countdown, /moon and /morse

**Done**, 10 December 2026, as one release (4.24), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.22: /countdown 10: counts down out loud, then "Go!"
- 4.23: /moon: the moon's phase and the next full or new moon.
- 4.24: /morse hello: Morse code beeps.

**Your checklists:** in the CHANGELOG, versions 4.22 to 4.24.

---

## Versions 4.25 to 4.27: follow one person, a name once, and /topics

**Done**, 10 December 2026, as one release (4.27), and confirmed by you with NVDA. You asked for ideas for the chat itself, and then for all three.

**What you get:**
- 4.25: Alt+Shift+Up and Down, or /follow: one person's messages.
- 4.26: "Say a name only once" in a row, on the Speech tab, off at first.
- 4.27: /topics: every topic since you joined; Enter copies one.

**Your checklists:** in the CHANGELOG, versions 4.25 to 4.27.

---

## Versions 4.28 to 4.30: both ends, your mentions in place, and where you are

**Done**, 10 December 2026, as one release (4.30), and confirmed by you with NVDA. You asked for all three ideas for moving around the messages.

**What you get:**
- 4.28: Alt+Shift+Home and End, or /oldest and /newest: the oldest or newest message.
- 4.29: Control+Shift+Page Up and Down, or /mentionback and /mentionnext: messages that name you, in place.
- 4.30: Alt+Shift+H, or /position: where you are reading.

**Your checklists:** in the CHANGELOG, versions 4.28 to 4.30.

---

## Versions 4.31 to 4.33: mark, answer and copy the message you are reading

**Done**, 10 December 2026, as one release (4.33), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.31: Alt+Shift+X marks the message you are on, Alt+Shift+J goes back (/mark, /gomark).
- 4.32: Alt+Shift+Y, or /answerthis: answer whoever sent it.
- 4.33: Alt+Shift+E, or /copythis: copy it.

**Your checklists:** in the CHANGELOG, versions 4.31 to 4.33.

---

## Versions 4.34 to 4.36: one channel only, open its link, and about the sender

**Done**, 10 December 2026, as one release (4.36), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.34: a Keys tab setting, off at first (Alt+H): the reading keys stay in the channel you are in.
- 4.35: Alt+Shift+U, or /openthis: open the link in the message you are reading.
- 4.36: Alt+Shift+V, or /aboutthis: about whoever sent it.

**Your checklists:** in the CHANGELOG, versions 4.34 to 4.36.

---

## Versions 4.37 to 4.39: read on, go back in time, and return after a jump

**Done**, 10 December 2026, as one release (4.39), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.37: Alt+Shift+G, or /readon: read on from the message you are on to the newest.
- 4.38: /ago 10m: the first message from 10 minutes ago.
- 4.39: Alt+Shift+Z, or /return: back to where you were before a jump.

**Your checklists:** in the CHANGELOG, versions 4.37 to 4.39.

---

## Versions 4.40 and 4.41: go to its channel, and answer there

**Done**, 10 December 2026, as one release (4.41), and confirmed by you with NVDA. You asked for all three ideas; the first, saying the channel when it changes, was already there (every message names its channel once you are in more than one), so it was left out.

**What you get:**
- 4.40: Alt+Shift+Enter, or /gothere: go to the channel the message you are reading came from.
- 4.41: a Keys tab setting, off at first (Alt+Y): Alt+Shift+Y answers in that channel.

**Your checklists:** in the CHANGELOG, versions 4.40 and 4.41.

---

## Versions 4.42 to 4.44: the list follows, what came while you read, and a place for each channel

**Done**, 10 December 2026, as one release (4.44), and confirmed by you with NVDA. You asked for all three. Each is a Keys tab choice, off at first.

**What you get:**
- 4.42: the message list follows the reading keys (Alt+F).
- 4.43: "End of messages" says how many came while you were reading back (Alt+W).
- 4.44: each channel keeps its own reading place (Alt+K).

**Your checklists:** in the CHANGELOG, versions 4.42 to 4.44.

---

## Versions 4.45 to 4.47: Tab for channels, Escape empties, and a warning when they are not there

**Done**, 10 December 2026, as one release (4.47), and confirmed by you with NVDA. You asked for all three. Each is a Keys tab choice, off at first.

**What you get:**
- 4.45: Tab finishes channel names, #py to #python (Alt+N).
- 4.46: Escape empties the typing box; Up brings it back (Alt+E).
- 4.47: a warning when you address someone who is not in the channel (Alt+A).

**Your checklists:** in the CHANGELOG, versions 4.45 to 4.47.

---

## Version 4.48: did you mean?

**Done**, 11 December 2026, as one release (4.48), and confirmed by you with NVDA. You asked for three ideas, but two were already in the program: /back (Alt+Shift+B) already switches between your last two places, and the reading keys already skip your own messages. So only this one was built. It is a Keys tab choice, off at first.

**What you get:**
- 4.48: "Unknown command /jion. Did you mean /join?" (Alt+M).

**Your checklists:** in the CHANGELOG, version 4.48.

---

## Versions 4.49 to 4.51: forgot the slash, skip bots, and how long ago

**Done**, 11 December 2026, as one release (4.51), and confirmed by you with NVDA. You asked for all three. Each is a Keys tab choice, off at first.

**What you get:**
- 4.49: ask before sending "join #python" without its slash (Alt+S).
- 4.50: the reading keys skip messages from bots (Alt+B).
- 4.51: the reading keys say how long ago each message came (Alt+G).

**Your checklists:** in the CHANGELOG, versions 4.49 to 4.51.

---

## Versions 4.52 to 4.54: /amsg, questions, and the next person speaking

**Done**, 11 December 2026, as one release (4.54), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.52: /amsg sends a message to every channel you are in on this server.
- 4.53: Alt+Shift+F5 and F6 (/questionback, /questionnext) step through questions.
- 4.54: Alt+Shift+F7 and F8 (/speakerback, /speakernext) go back or on to where someone else starts talking.

The keys first suggested, Control+Shift with brackets, comma and period, cannot be used: the program's keys can only be letters, digits, the comma and named keys. So these use free Alt+Shift function keys.

**Your checklists:** in the CHANGELOG, versions 4.52 to 4.54.

---

## Versions 4.55 to 4.57: talk privately, skip short messages, and pass it on

**Done**, 11 December 2026, as one release (4.57), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.55: Alt+Shift+F9 (/privatethis) talks privately with whoever sent the message you are on.
- 4.56: the reading keys skip very short messages (Keys tab, Alt+O, off at first).
- 4.57: /forwardthis and a name (Alt+Shift+F11) sends the message you are on to someone, privately.

**Your checklists:** in the CHANGELOG, versions 4.55 to 4.57.

---

## Versions 4.58 to 4.60: links, a refused message, and a split message

**Done**, 11 December 2026, as one release (4.60), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.58: Alt+Shift+F1 and F2 (/linkback, /linknext) step through messages with links.
- 4.59: a message a channel refuses goes back in the typing box (Keys tab, Alt+U, off at first).
- 4.60: ask before sending a message that goes in several parts (Keys tab, Alt+V, off at first).

**Your checklists:** in the CHANGELOG, versions 4.58 to 4.60.

---

## Versions 4.61 to 4.63: back when you talk, friends' messages, and since you last spoke

**Done**, 11 December 2026, as one release (4.63), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.61: marked back when you talk after /away (Away tab, Alt+T, off at first). Also a fix for 4.59: a refused message is no longer forgotten by /fix.
- 4.62: Control+Shift+F1 and F2 (/friendback, /friendnext) step through friends' messages.
- 4.63: Control+Shift+F3 (/sincemine) goes to the first message since you last spoke here.

**Your checklists:** in the CHANGELOG, versions 4.61 to 4.63.

---

## Versions 4.64 to 4.66: quiet while reading back, operators' messages, and Control+J to the first unread

**Done**, 11 December 2026, as one release (4.66), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.64: new messages are not spoken while you read back (Keys tab, Alt+D, off at first).
- 4.65: Control+Shift+F4 and F5 (/opback, /opnext) step through operators' messages.
- 4.66: Control+J goes to the first unread message (Keys tab, Alt+J, off at first).

**Your checklists:** in the CHANGELOG, versions 4.64 to 4.66.

---

## Versions 4.67 and 4.68: Shift+Enter for an action, and the reading keys say the number

**Done**, 11 December 2026, as one release (4.68), and confirmed by you with NVDA. You asked for three ideas, but the first, going to someone's messages with /from, was already close to the program's /from (release 3.64), which reads someone's last messages. So only these two were built. Each is a Keys tab choice, off at first.

**What you get:**
- 4.67: Shift+Enter sends what you typed as an action (Alt+I).
- 4.68: the reading keys say where each message is, such as 12 of 40 (Alt+X).

**Your checklists:** in the CHANGELOG, versions 4.67 and 4.68.

---

## Versions 4.69 to 4.71: skip hushed people, /ago at a time, and ask before a big channel

**Done**, 11 December 2026, as one release (4.71), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.69: the reading keys skip people you hushed (Keys tab, Alt+Q, off at first).
- 4.70: /ago at 14:00 goes to the first message from that time.
- 4.71: ask before sending in a channel of more than 500 people (Keys tab, Alt+Z, off at first).

**Your checklists:** in the CHANGELOG, versions 4.69 to 4.71.

---

## Versions 4.72 to 4.74: ten at a time, first messages, and ask before repeating

**Done**, 11 December 2026, as one release (4.74), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.72: Shift+F5 and F6 (/tenback, /tennext) move 10 messages back or on.
- 4.73: Shift+F7 and F8 (/firstback, /firstnext) step through each person's first message.
- 4.74: ask before sending the same message twice in a row (Keys tab, Alt+2, off at first). The Keys tab has
  no free letters left, so this one uses a digit.

**Your checklists:** in the CHANGELOG, versions 4.72 to 4.74.

---

## Versions 4.75 to 4.77: your own messages, actions, and long messages

**Done**, 11 December 2026, as one release (4.77), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.75: Alt+F1 and F2 (/mineback, /minenext) step through the messages you sent, among all printed lines.
- 4.76: Alt+F5 and F6 (/actionback, /actionnext) step through actions.
- 4.77: Alt+F7 and F8 (/longback, /longnext) step through messages longer than 200 letters.

**Your checklists:** in the CHANGELOG, versions 4.75 to 4.77.

---

## Versions 4.78 to 4.80: where conversations start, answers to someone, and long quiets

**Done**, 11 December 2026, as one release (4.80), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.78: Alt+F11 and F12 (/gapback, /gapnext) step through messages after 10 minutes of quiet.
- 4.79: Control+F1 and F3 (/toback, /tonext) step through messages to whoever sent the one you are on.
- 4.80: the reading keys say a quiet of 10 minutes or more (Keys tab, Alt+3, off at first).

**Your checklists:** in the CHANGELOG, versions 4.78 to 4.80.

---

## Versions 4.81 to 4.83: Control+Backspace, join the channel named, and a message's words to the typing box

**Done**, 11 December 2026, as one release (4.83), and confirmed by you with NVDA. You asked for all three, with the first as a choice.

**What you get:**
- 4.81: Control+Backspace deletes the word before the cursor (Keys tab, Alt+4, off at first).
- 4.82: Alt+F9 (/jointhis) joins the channel named in the message you are on.
- 4.83: Control+F9 (/usethis) puts the words of the message you are on in the typing box.

**Your checklists:** in the CHANGELOG, versions 4.81 to 4.83.

---

## Versions 4.84 to 4.86: their name where you type, what a message answers, and questions to you

**Done**, 11 December 2026, as one release (4.86), and confirmed by you with NVDA. You asked for all three.

**What you get:**
- 4.84: Shift+F9 (/namethis) puts the name of whoever sent the message you are on where you are typing.
- 4.85: Shift+F4 (/answered) goes to the message the one you are on answers.
- 4.86: Alt+F3 and Alt+Shift+F3 (/askedback, /askednext) step through questions to you.

**Your checklists:** in the CHANGELOG, versions 4.84 to 4.86.

---

## Versions 4.87 to 4.90: unanswered questions, who talked since here, Enter reads on, and telling your channels when you go away

**Done**, 11 December 2026, as one release (4.90), and confirmed by you with NVDA. You asked for all three ideas, and for custom away messages. /away with your own reason, /awayfor and a profile status already existed, so 4.90 adds only what was missing: telling your channels, in your own words.

**What you get:**
- 4.87: Control+F5 (/unanswered) says the questions to you not answered yet.
- 4.88: Shift+F1 (/talkers) says who spoke since the message you are on.
- 4.89: Enter in an empty typing box reads the next message (Keys tab, Alt+5, off at first).
- 4.90: /away tells your channels "* Apple is now away: sleeping", and "* Apple is back" (Away tab, Alt+N, off at first, with your own wordings).

**Your checklists:** in the CHANGELOG, versions 4.87 to 4.90.

---

## Version 4.91: say why and how long you were away

**Done**, 11 December 2026, and confirmed by you with NVDA. You asked for coming back to say how long you were away, such as "apple is back, has been sleeping for 2 hours".

**What you get:** "When I come back, also say why and how long I was away" (Away tab, Alt+H, off at first): "* Apple is back, has been sleeping for 2 hours and 15 minutes". Your own back wording can use {reason} and {time}. It needs "Tell my channels" ticked too.

**Your checklist:** in the CHANGELOG, version 4.91.

---

## Versions 4.92 and 4.93: the reading keys skip hidden messages, and notes about people

**Done**, 11 December 2026, as one release (4.93), and confirmed by you with NVDA. You asked for all three ideas. The first, quiet words, was not built: /hidewords (release 3.44) already keeps a subject out. Checking it showed the reading keys still read what it hides, so 4.92 offers to skip those.

**What you get:**
- 4.92: the reading keys skip messages /hidewords hides (Keys tab, Alt+6, off at first).
- 4.93: /personnote keeps notes about people, said the first time they talk; Shift+F12 (/notethis) says the note for whoever sent the message you are on.

**Your checklists:** in the CHANGELOG, versions 4.92 and 4.93.

---

## Versions 4.94 to 4.96: a voice for one person, going forward to the answer, and saving a note from a message

**Done**, 11 December 2026, as one release (4.96), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 4.94: /personvoice gives one person a Windows voice of their own, as /channelvoice does for a channel; it comes before a channel's voice.
- 4.95: Control+Shift+F11 (/answeredby) goes to the next message that starts with the sender's name: the other way from Shift+F4.
- 4.96: /notethis and words saves a note about whoever sent the message you are on.

**Your checklists:** in the CHANGELOG, versions 4.94 to 4.96.

---

## Versions 4.97 to 5.0: more about people, and a click when someone types

**Done**, 11 December 2026, as one release (5.0), and confirmed by you with NVDA. You asked for all three ideas, and for a click and the name when someone types.

**What you get:**
- 4.97: /aboutthis (Alt+Shift+V) also says your note and their voice.
- 4.98: a Speech tab choice (Alt+2), off at first: your note when they join a channel you are in.
- 4.99: /personnote here.
- 5.0: a Speech tab choice (Alt+1), off at first: someone starting to type to you, or in the channel you are in, is a click (typing.wav) and their name.

**Your checklists:** in the CHANGELOG, versions 4.97 to 5.0.

---

## Version 5.1: fixes from an audit of 4.69 to 5.0

**Done**, 11 December 2026, and confirmed by you with NVDA. You asked for an audit of the code and bugs, and a wiring check. Every command, key, menu item and setting was joined up. Fixed: the typing click ignored a channel's speech choice and hushed people; the answer keys could jump to another channel; /msg and /me did not count as answering; and the user guide did not name 27 older commands.

**Your checklist:** in the CHANGELOG, version 5.1.

---

## Version 5.2: the typing click in every channel

**Done**, 11 December 2026, and confirmed by you with NVDA. You asked for a choice of the typing click for the channel in front only, or for every channel. A Speech tab choice (Alt+3), off at first, adds every channel, with the channel's name.

**Your checklist:** in the CHANGELOG, version 5.2.

---

## Versions 5.3 and 5.4: go to where someone last spoke, and /aboutthis says away

**Done**, 11 December 2026, as one release (5.4), and confirmed by you with NVDA. You picked the second and third ideas; the first, /typing all, was left out.

**What you get:**
- 5.3: /lastgo bob goes to where bob last spoke, with your reading place on that message.
- 5.4: /aboutthis (Alt+Shift+V) says when the sender is marked away.

**Your checklists:** in the CHANGELOG, versions 5.3 and 5.4.

---

## Versions 5.5 to 5.7: two people's conversation, a channel waking up, and the link to the typing box

**Done**, 11 December 2026, as one release (5.7), and confirmed by you with NVDA. You asked for all three ideas. Control+Alt keys were planned, but the program keeps them for NVDA, so Control+Shift+1, 2 and 3 are used.

**What you get:**
- 5.5: Control+Shift+1 and 2 (/betweenback, /betweennext) follow two people's conversation.
- 5.6: a Speech tab choice (Alt+4), off at first: "#python wakes up" after 10 minutes of quiet.
- 5.7: Control+Shift+3 (/linkthis) puts a message's link in the typing box.

**Your checklists:** in the CHANGELOG, versions 5.5 to 5.7.

---

## Versions 5.8 to 6.0: a channel by part of its name, new messages when you move, Tab finishes words

**Done**, 11 December 2026, as one release (6.0), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 5.8: /channel py goes to #python when only one has py in its name.
- 5.9: a Speech tab choice (Alt+5), off at first: moving to a channel says how many new messages it has.
- 6.0: a Keys tab choice (Alt+7), off at first: Tab finishes long words people used in the channel.

**Your checklists:** in the CHANGELOG, versions 5.8 to 6.0.

---

## Versions 6.1 to 6.3: a channel's name only when it changes, when they joined, and /myquestion

**Done**, 11 December 2026, as one release (6.3), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 6.1: a Speech tab choice (Alt+6), off at first: a channel's name is said only when it changes.
- 6.2: /aboutthis (Alt+Shift+V) says when the sender joined the channel.
- 6.3: /myquestion says whether anyone answered your last question here, and goes to the answer.

**Your checklists:** in the CHANGELOG, versions 6.1 to 6.3.

---

## Versions 6.4 to 6.6: /speak friends, the last talker's name, and notes in the people list

**Done**, 11 December 2026, as part of release 6.7, and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 6.4: /speak friends speaks only your friends, and mentions, in one channel.
- 6.5: Control+Shift+4 (/namelast) puts the last talker's name in the typing box.
- 6.6: a Window tab choice (Alt+1), off at first: the people list says your notes.

**Your checklists:** in the CHANGELOG, versions 6.4 to 6.6.

---

## Version 6.7: tell people about the program

**Done**, 11 December 2026, and confirmed by you with NVDA. You asked for it while 6.4 to 6.6 were being built.

**What you get:** Control+Shift+5 (/shareclient) puts a message about the program, by your nickname, with the link to the newest release, in the typing box.

---

## Versions 6.8 to 7.0: fill-in words in phrases, key help, and /whatsnew

**Done**, 11 December 2026, as one release (7.0), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 6.8: {name}, {channel} and {me} in saved phrases are filled in.
- 6.9: Control+Shift+6 (/keyhelp): keys say what they do instead of doing it, until Escape.
- 7.0: /whatsnew says what is new in the version you have.

**Your checklists:** in the CHANGELOG, versions 6.8 to 7.0.

---

## Versions 7.1 to 7.4: emoji

**Done**, 12 December 2026, as one release (7.4), and confirmed by you with NVDA. You asked for emoji support and chose all four parts.

**What you get:**
- 7.1: Control+Shift+7 (/emoji): a list of emoji to search by name.
- 7.2: /emoji and a word puts the best match in the typing box.
- 7.3: a Keys tab choice (Alt+8), off at first: :smile: codes become emoji in what you send.
- 7.4: a Speech tab choice (Alt+7), off at first: emoji said by name.

**Your checklists:** in the CHANGELOG, versions 7.1 to 7.4.

---

## Versions 7.5 to 7.7: recent emoji, any emoji as a reaction, Tab for emoji codes

**Done**, 12 December 2026, as one release (7.7), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 7.5: the emoji list puts the ones you used last first, and keeps them.
- 7.6: "Other emoji" in Shift+F2's reactions, and /react with a name.
- 7.7: Tab finishes emoji codes, with the Keys tab's emoji codes choice ticked.

**Your checklists:** in the CHANGELOG, versions 7.5 to 7.7.

---

## Versions 7.8 to 8.0: hush for a while, capitals, take back a message

**Done**, 12 December 2026, as one release (8.0), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 7.8: /hush bob 30m hushes someone only for a while.
- 7.9: words in capitals said in ordinary letters (Speech tab, Alt+8), off at first.
- 8.0: wait 3 seconds before sending, so Escape or /takeback can take it back (Keys tab, Alt+9), off at first.

**Your checklists:** in the CHANGELOG, versions 7.8 to 8.0.

---

## Versions 8.1 to 8.3: automatic fixes, a capital to start, ask before closing

**Done**, 12 December 2026, as one release (8.3), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 8.1: /autofix teh = the fixes a word in every message you send.
- 8.2: start the messages you send with a capital letter (Keys tab, Alt+1), off at first.
- 8.3: ask before closing when something is not sent yet (Window tab, Alt+2), off at first.

**Your checklists:** in the CHANGELOG, versions 8.1 to 8.3.

---

## Versions 8.4 to 8.6: away when locked, start where you left off, /sendwait

**Done**, 12 December 2026, as one release (8.6), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 8.4: marked away while the computer is locked (Away tab, Alt+L), off at first.
- 8.5: start in the channel you were in when you closed (Window tab, Alt+3), off at first.
- 8.6: /sendwait chooses how many seconds a message waits before it is sent.

**Your checklists:** in the CHANGELOG, versions 8.4 to 8.6.

---

## Versions 8.7 to 8.9: typed lines kept, /autofix in actions, private chats at start

**Done**, 12 December 2026, as one release (8.9), and confirmed by you with NVDA. You asked for all three ideas.

**What you get:**
- 8.7: remember what you typed after closing, for Up and Down (Keys tab, Alt+0), off at first.
- 8.8: /autofix fixes /me and Shift+Enter actions too (with no capital letter added).
- 8.9: starting where you left off also goes back to a private conversation.

**Your checklists:** in the CHANGELOG, versions 8.7 to 8.9.

---

## Version 9.0: fake channels left out of the channel list

**Done**, 12 December 2026, as one release (9.0), and confirmed by you with NVDA. You reported the channel list showing only fake channels.

**What you get:**
- 9.0: the channel list leaves out fake channels made to stop spam bots, says how many, and reminds you to refresh later.

**Your checklist:** in the CHANGELOG, version 9.0.

---

## Version 9.1: security fixes from GitHub issues 1 to 11

**Done**, 12 December 2026, as one release (9.1), and confirmed by you with NVDA. You asked me to review and fix the issues on GitHub.

**What you get:** fixes for backups, kept typing, link titles, signing in, file transfers and scripts (issues 1 to 11).

**Left for you:** issue 12 (signing, building on GitHub, immutable releases, and whether to install for the current user by default) and issue 13 (turning on private vulnerability reporting) need your GitHub account or a decision.

**Your checklist:** in the CHANGELOG, version 9.1.

---

## Version 9.2: one key for a channel's speech, off and on

**Done**, 12 December 2026, as one release (9.2), and confirmed by you with NVDA. You asked for keys to turn speech off and on per channel.

**What you get:** Control+Shift+9, or /speak toggle, turns the channel you are in silent, or back as it was.

**Your checklist:** in the CHANGELOG, version 9.2.

---

## Version 9.3: security fixes from GitHub issues 16 to 18

**Done**, 12 December 2026, as one release (9.3), and confirmed by you with NVDA. You asked me to fix the new issues 16, 17 and 18.

**What you get:** link titles really kept off your home network and stopped on time; files you offer safe on shared Wi-Fi; nothing typed to NickServ kept, however it was sent.

**Left for you:** issue 15 (GitHub settings) and issue 19 (a lock file, which needs pip-tools installed) wait for your OK. Pull request 14 (Mac support) waits for your decision.

**Your checklist:** in the CHANGELOG, version 9.3.

---

## Version 9.4: closing the channel list no longer crashes

**Done**, 12 December 2026, as one release (9.4), and confirmed by you with NVDA. You found that Escape on the channel list crashed the program.

**What you get:** the channel list's timers stop before the window closes, so Escape no longer crashes it.

**Your checklist:** in the CHANGELOG, version 9.4.

---

## Version 9.5: a choice of how often the typing click says the name

**Done**, 12 December 2026, as one release (9.5), and confirmed by you with NVDA. You asked why a name was said again and again, and for a choice.

**What you get:** "Say the name with the typing click" (Speech tab, Alt+9): every time, at most once a minute for each person, or never.

**Your checklist:** in the CHANGELOG, version 9.5.

---

## The order, and why

| Version | What | Why there |
|---|---|---|
| 2.1 | Find any action (Control+K) | Makes everything that follows easy to find |
| 2.2 | Networks, first start, registering | The first five minutes, for new people |
| 2.3 | Second nicknames, keys, connect commands | Common annoyances on connecting |
| 2.4 | Who someone is (Control+I) | Small, and makes the people list more useful |
| 2.5 | What you missed (Control+M) | Builds on auto-away (1.8) |
| 2.6 | Calm busy channels (Control+E) | Big channels are where speech gets too much |
| 2.7 | Long messages, pasted lines | Stops lost text and flooding |
| 2.8 | Channel operator tools (Control+R) | For running a channel of your own |
| 2.9 | Bouncers | After 2.5, as it shares the "missed" idea |
| 2.10 | Back up, portable | Separate, and needs nothing else |
| 2.11 | Other screen readers, braille | Needs other people to test |
| 2.12 | Colours and formatting | Least needed, so last |
| 3.0 | Tutorial guide, review, signing | Last, so it covers everything above |

**Needs you, before or during:** signing needs a certificate in your name; the update check needs an address; bouncers and JAWS need someone who has them. Everything else I can do and test here, with your NVDA checklist at the end of each.

Say "start 2.1" to begin, or change the order, drop something, or add your own, and I will update this plan first.

---

# Earlier plan: versions 1.4 to 2.0 (all done and confirmed)

## What came after version 1.3

Written 6 December 2026. Eleven additions, in the order I would make them. Each is a version of its own, made, tested and committed the same way as before, with a checklist in CHANGELOG.md for you to try with NVDA and "mark as past".

The same rules hold for every version:

- **Hotkeys over typing**: everything common gets a key.
- **Every key has a command**, enforced by test_keys.
- **New behaviour is off by default** and switched on in settings, unless it only adds something that did nothing before.
- **Safety first**: nothing from a server or another person can make the program open, run or send anything on its own.
- **No new dependencies** unless a version says otherwise and you agree first.

Keys chosen below are free today: F4, F11, Ctrl+O and Ctrl+D. F2 and Control+Shift+Z stay free on purpose, for your own /bind choices (the tests use them that way).

---

## Version 1.4: a searchable channel list (/list)

**Done**, 6 December 2026, and confirmed by you with NVDA. Two changes from this plan: searching is always done on your computer, as asking the server to filter (ELIST) only matches names, not topics; and the busiest 1,000 matches are shown, not every one, as filling the list with more made it slow.

**What you get:** F11, or /list, asks the server for its channels and opens a window: a search box first (Alt+S), then the list, each line read as "#python, 1,204 people: The Python programming language". Typing in the search box narrows the list by name and topic as you type. Enter, or Alt+J, joins the channel you are on, and the window closes. /list python opens it already searched.

**How:**
- New `ui/channel_list.py` (the window) and a collector in `network/irc_events.py` for replies 321, 322 and 323.
- While the list arrives, the window says "Getting the channel list, 3,000 so far" and updates every second, so a big network (Libera has over 50,000 channels) never freezes it.
- At most 100,000 channels kept, each topic cut to 300 characters, and formatting codes taken out.
- Where the server allows it (ELIST in its 005 reply), /list python asks the server for the filter, which is much quicker.
- A list fetched in the last 10 minutes is reused; Alt+R in the window gets it again.

**Tests:** collecting a long list in pieces; searching; joining; the limits; the window's labels and Alt keys (check_labels).

**Your checklist:** F11 on Libera; type "python" and hear the list shrink; Enter joins.

---

## Version 1.5: a friends list (/notify)

**Done**, 6 December 2026, and confirmed by you with NVDA. Also added: /notify list, and the first answer after connecting is said as one line, "Friends online now: bob and carol", instead of one line each. Then, as you asked: a Friends tab in settings, and the main window's two checkboxes moved to the Speech tab, with Alt+S and Alt+W kept as keys. And settings grouped by what they are about, in nine tabs (the IRCv3 tab spread over the others).

**What you get:** /notify add bob. NVDA then says "bob is online" and "bob went offline" on that server. F4, or /notify on its own, says who is online now. /notify remove bob takes them off. The people list's menu gets "Tell me when they come and go".

**How:**
- The list is kept per server, in settings.
- Where the server offers MONITOR (its 005 reply), the program uses it: the server tells it, instantly, with replies 730 and 731.
- Elsewhere it asks with ISON once a minute, using one line for many names.
- A sound for it, "notify", in sound packs.
- At most 200 names per server.
- A script event, on *:NOTIFY: and on *:UNOTIFY:, as in mIRC.

**Tests:** MONITOR and ISON, both against the fake server; a reconnect sends the list again; names changing case; the limit.

**Your checklist:** add someone, see them come online and go offline; F4 says who is on.

---

## Version 1.6: notifications and the system tray

**Done**, 6 December 2026, and confirmed by you with NVDA. One change from this plan: the choices are on a Notifications tab of their own, not the Window tab, since settings are now grouped by what they are about.

**What you get**, on the Window tab of settings, each off by default:
- **"Show a Windows notification for mentions and private messages when the program is not in front."** Clicking it brings the program forward, in that conversation.
- **"Flash the taskbar button"** for the same.
- **"Keep running in the system tray when the window is closed."** The tray icon's menu has Show and Quit, and Enter on it shows the window. /quit, or Quit from that menu, really closes.

**How:**
- wx.adv.NotificationMessage, RequestUserAttention and wx.adv.TaskBarIcon. All come with wxPython, so nothing new is installed.
- At most one notification every 5 seconds; a burst becomes "3 new messages".
- Nothing private shows on the lock screen: the notification says who and where, never the message, unless you tick "Show the message in notifications".
- Speech through NVDA is unchanged.

**Tests:** what triggers a notification, and what does not, in the hidden window; closing hides to the tray only with the setting; /quit still quits.

**Your checklist:** with another program in front, a mention brings a notification NVDA reads, and Windows+B finds the tray icon.

---

## Version 1.7: resuming file transfers (DCC RESUME)

**Done**, 6 December 2026, and confirmed by you with NVDA. One addition: if the other program does not agree to carry on within 30 seconds, the file starts from the beginning instead of failing.

**What you get:** when a file stops part way, the part received is kept, and /dcc says "report.pdf from bob, stopped at 60 percent". If bob offers the same file again, NVDA says "bob offers report.pdf again. You have 60 percent of it" and /dcc accept carries on from there. /dcc close on a stopped one deletes the part. Files you send can be resumed by the other person too.

**How:**
- The mIRC RESUME and ACCEPT messages.
- A part file is only matched when the name and size both match, the same person offers it, and it is in your downloads folder.
- Part files older than 7 days are tidied away when the program starts, and you are told.

**Tests:** a transfer broken and resumed, both ways, between two ends on this computer; a size that does not match is a fresh file; a resume offset past the end is refused.

**Your checklist:** stop a big transfer half way (/dcc close), have them send it again, and it finishes from where it stopped.

---

## Version 1.8: going away by yourself (auto-away)

**Done**, 6 December 2026, and confirmed by you with NVDA. Two changes from this plan: the choices are on an Away tab of their own, and the program looks every 5 seconds, not every minute, so you are marked back as soon as you use the computer.

**What you get:** on the Speech tab of settings (or a new General tab, if Speech grows too full), "Mark me away after this many minutes without using the computer" (0 for never, the default) and the away message. You are marked back as soon as you use the computer. While away, NVDA says nothing new about it; /away still works by hand and is never undone by auto-away.

**How:**
- Windows' GetLastInputInfo, through ctypes, which counts any key or mouse use in any program, not just this one.
- Checked once a minute.
- The same AWAY line /away sends, on every connected server.

**Tests:** a pretend idle time going past and coming back; a hand-set /away is left alone; 0 means never.

**Your checklist:** set 1 minute, leave the computer, and others see you away; touch a key and you are back.

---

## Version 1.9: reading the chat logs in the program

**Done**, 6 December 2026, and confirmed by you with NVDA.

**What you get:** Ctrl+O, or /readlog, opens a window listing your logs: server, channel and day, newest first. Enter opens one in a read-only text box NVDA reads line by line. Control+F searches every log for a word and lists where it was said; Enter on a result opens that day at that line. /readlog #python goes straight to that channel. /logs still opens the folder.

**How:**
- New `ui/log_reader.py`.
- Reading large logs in pieces, so a year of logs opens quickly.
- Only files inside the logs folder are ever opened.

**Tests:** listing, opening, searching across days, a missing or damaged file.

**Your checklist:** Ctrl+O, open yesterday's log for a channel, find a word.

---

## Version 1.10: spelling in the typing box

**Done**, 6 December 2026, and confirmed by you with NVDA. Two changes from this plan: the checkbox says "Check spelling of what I type", since nothing happens as you type, only when you press Control+D; and your own words are kept in a file of the program's (spelling_words.txt), not added to Windows' word list, which other programs share.

**What you get:** on the Speech tab, "Check spelling as I type" (off by default). Then a misspelt word is not underlined (that helps nobody with NVDA); instead Ctrl+D, or /spell, says the misspelt words in what you have typed. Ctrl+D again on a word offers suggestions in a small list; Enter puts the chosen one in. Words you add are remembered (Alt+A in that list).

**How:**
- The spell checker built into Windows 10 and 11 (ISpellCheckerFactory), through ctypes, so no dictionary has to be shipped. It uses your Windows language.
- Nicknames in the channel, channel names and web addresses never count as misspelt.
- If Windows has no spell checker, it says so.

**Tests:** with a pretend spell checker: finding words, skipping nicknames and links, putting a suggestion in, the added-words file.

**Your checklist:** type "teh" with it on; Ctrl+D says it, and a suggestion replaces it.

---

## Version 1.11: sound packs, second version

**Done**, 6 December 2026, and confirmed by you with NVDA. You chose more events, hearing sounds before choosing, a volume for each pack, sounds per channel, and zip packs; not pack.txt. OGG was left out, as Windows cannot play it without a new library. A friend coming online and highlight words already had sounds (notify and mention), so the new events are your own message, a notice, an invite, being kicked, and a DCC offer.

You said the first version was rudimentary, so this one starts with a question to you before anything is made: what is missing? My suggestions:

- **More events:** your own message sent, a DCC offer, a friend coming online (1.5), a notification (1.6), a notice, an invite, a kick of you, highlight words.
- **A pack.txt** in each pack, with its name, who made it and a line about it, said when you choose it with F6.
- **A Sounds tab** that plays each event's sound as you move through it, so you can hear a pack before choosing it.
- **Volume for each pack**, and OGG files as well as WAV, if that can be done without new dependencies.
- **Sounds per channel**: a quieter sound for a busy channel.
- **Packs as zip files**: drop one in the sounds folder and it is unpacked safely, with no file outside the pack and no paths.

**Your checklist:** made from your answers.

---

## Version 2.0: an installer, and a safe update check

**Done**, 6 December 2026, and confirmed by you with NVDA. You said yes to installing Inno Setup (with winget, for you only). The installer also offers installing only for you, without Windows asking to allow it. The update check is built and tested, but not offered: there is no address yet, so the checkbox is hidden and /update says so. Filling in UPDATE_ADDRESS in app_info.py turns it on. Not signed: that still needs a certificate in your name.

**What you get:**
- **SimpleIRC-2.0-setup.exe**, which installs to Program Files, adds Start menu and, if you choose, desktop shortcuts, and appears in Windows' installed apps list to uninstall. Your settings in AppData are kept on uninstall unless you tick "Also remove my settings". The zip stays, for running without installing.
- **On the Privacy tab, "Tell me when a new version is out"** (off by default). Once a day it asks one fixed web address for the latest version number, and says if there is a newer one. It never downloads or runs anything by itself.

**How:** Inno Setup builds the installer. It is free, and its installers read well with NVDA. build_exe.py makes both the installer and the zip.

**Needs you first:**
- **Signing**, which stops Windows SmartScreen warning "Windows protected your PC". It needs a code-signing certificate in your name: Azure Trusted Signing costs about 10 US dollars a month, and other certificates cost more. I can only add signing once you have one.
- **The update check** needs somewhere to put the version number, such as a web page or a release page you run. I will not create one for you. Until there is one, this part waits.

**Your checklist:** install, run from the Start menu, uninstall.

---

## Alongside: the rare test crash

Once in about 64 full test runs, the tests crashed. The tests now record where a crash happens.

**Found, 8 December 2026: not the program.** The record always pointed inside Python's own code (dataclasses.fields), never the program's. A 40-line script with no project code at all crashes or goes wrong within a second, nearly every run, on Python 3.15.2 and 3.14.3, on the fast cores and the efficiency cores alike. Python 3.13 never failed the same script. It goes wrong at a different moment each run, even with Python's random seed fixed, which a bug in Python would not do, and nobody else reports anything like it. The computer has an Intel Core i9-14900KF, a processor family known to become unstable; Intel's fix (microcode 0x12F) is loaded, but it cannot undo damage done before it. So the likely cause is the processor, and the program needs no change. Until it is sorted out, a rare crash in the tests is not a reason to hold back a version.

**Getting worse, 11 December 2026.** It broke about one full test run in three, and refused commits twice in a row. Windows logged the processor reporting its own errors on 3 and 8 December ("Corrected Machine Check, Internal parity error, Processor Core"), and other programs crash too, Microsoft Defender among them. The real fix is a replacement processor: Intel's warranty for this fault runs 5 years from purchase.

**Until then, check.py copes with it** (you asked for this). When the tests fail only the way this fault does (Python crashing inside its own files, or failures that all happened in its dataclasses code), check.py says so and runs the tests again, at most twice more. Any other failure still fails at once, so a real bug still stops a commit. tests/test_check_script.py checks it tells the two apart.

---

## The order, and why

| Version | What | Why there |
|---|---|---|
| 1.4 | Channel list | The biggest gap: finding places to talk |
| 1.5 | Friends list | Small, and its sound feeds 1.11 |
| 1.6 | Notifications and tray | Most useful with other windows in front |
| 1.7 | DCC resume | Finishes DCC, while it is fresh |
| 1.8 | Auto-away | Small and separate |
| 1.9 | Reading logs | Needs nothing else |
| 1.10 | Spelling | The most new code against Windows itself |
| 1.11 | Sound packs | After 1.5 and 1.6 add their events, and after your answers |
| 2.0 | Installer, update check | Last, so it installs everything above; parts need you |

Say "start 1.4" to begin, or change the order, drop something, or add your own, and I will update this plan first.
