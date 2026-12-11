# Simple IRC Client release notes

## Features at a glance

- Speaks new messages as they arrive, with quiet mode, a choice
  per channel, and keys to hear the latest messages again.
- Every action has a hotkey, and every hotkey is also a command. Keys can be
  changed with /bind.
- Several servers at once, reconnecting by itself when a connection drops.
- Signing in to your account, with the password protected by the OS, or with a
  certificate. Connections are encrypted (TLS), and can go through a proxy
  such as Tor.
- Optional separate windows for each channel, and an optional people list.
- Sounds, with sound packs you can make from your own WAV files.
- Links: a list of every web address posted, to copy or open, and an option
  to hear them as just their site.
- IRCv3: server times, ranks, away status, and, if you choose, history,
  typing notices and read markers.
- mIRC-style scripts, off until you switch them on.
- An ignore list, chat logs (off until you switch them on), and finding text
  in the messages.

## New in 9.5

- Simple IRC Client now runs on Apple Silicon Macs as well as Windows.
- The macOS release includes a self-contained application bundle, with Finder,
  Keychain, native spell checking, sound, and Apple Music integrations.
- The source uses uv for dependency management and packaging.
- The GitHub repository is now named SimpleIrc. OS-specific release files are
  listed on the [releases page](https://github.com/arfy8820/SimpleIrc/releases).

## New in 9.1

Security fixes, from reports on GitHub (issues 1 to 11):
- Backups leave out commands sent after connecting and channel passwords.
- "Remember what I typed" never keeps what you type to NickServ, or /mode.
- Link titles: never through a proxy or Tor, never your home network, at
  most 2 at a time, with a time limit.
- Signing in without sending your password checks the server's proof first.
- File transfers: offers pointing at your home network are turned down,
  only the person you offered to can connect, a chat flood is mostly quiet,
  and more kinds of risky file are named.
- Script errors are cleaned and not spoken over and over, and /load only
  loads from the scripts folder.

## New in 9.0

- The channel list (F11) leaves out the fake channels some servers show
  new connections to stop spam bots, says how many, and reminds you to
  refresh in a minute or two for the real list.


## Earlier releases

The release notes first accompanied Simple IRC Client 3.0 on 6 December 2026.
Simple IRC Client started as a Windows IRC client for NVDA users and was
tested in 44 small versions. See the [change log](CHANGELOG.md) for the full
history.

### NEW IN 8.9

- "Remember what I typed after the program closes, for Up and Down" (Keys
  tab, Alt+0), off at first. Commands that can carry a password are never
  kept.
- /autofix fixes actions too, with /me or Shift+Enter.
- Starting where you left off also goes back to a private conversation.

### NEW IN 8.6

- "Mark me away when I lock the computer" (Away tab, Alt+L), off at first.
- "When the program starts, go back to the channel I was in when I closed
  it" (Window tab, Alt+3), off at first.
- /sendwait 5 makes a message wait 5 seconds before it is sent, so there is
  longer to take it back.

### NEW IN 8.3

- /autofix teh = the fixes a word in every message you send.
- "Start the messages I send with a capital letter" (Keys tab, Alt+1), off
  at first.
- "Ask before closing when something is not sent yet" (Window tab, Alt+2),
  off at first: typed words, a waiting message or a file transfer.

### NEW IN 8.0

- /hush bob 30m hushes someone only for a while.
- "Say words written in capitals in ordinary letters" (Speech tab, Alt+8),
  off at first: I AM SO HAPPY is said in small letters.
- "Wait 3 seconds before sending a message" (Keys tab, Alt+9), off at
  first: Escape, or /takeback, puts a waiting message back in the typing
  box.

### NEW IN 7.7

- The emoji list puts the emoji you used last first, and keeps them.
- Any emoji as a reaction: Shift+F2's list ends with "Other emoji", and
  /react takes a name, such as /react fire.
- With emoji codes ticked on the Keys tab, Tab finishes :thu to
  :thumbsup:.

### NEW IN 7.4

- Control+Shift+7, or /emoji, opens a list of emoji to search by name.
  Enter puts the chosen one in the typing box.
- /emoji and a word, such as /emoji smile, puts the best match in the
  typing box.
- A Keys tab choice, off at first: :smile: and other emoji codes become
  emoji in messages you send.
- A Speech tab choice, off at first: the program's own speech says emoji
  by name, such as "grinning face".

### NEW IN 7.0

- Saved phrases can have {name}, {channel} and {me} in them, filled in when
  the phrase is put in the typing box.
- Control+Shift+6, or /keyhelp: key help. Each key says what it does
  instead of doing it, until Escape.
- /whatsnew says what is new in the version you have.

### NEW IN 6.7

- Control+Shift+5, or /shareclient, puts a message about this program, with
  your nickname and the GitHub address of the newest release, in the typing
  box, to send with Enter.

### NEW IN 6.6

- /speak friends: in the channel you are in, only your friends and messages
  that name you are spoken.
- Control+Shift+4, or /namelast, puts the name of whoever last spoke in the
  channel you are in in the typing box.
- A Window tab choice, off at first: the people list says your note about
  someone after their name.

### NEW IN 6.3

- A Speech tab choice, off at first: say a channel's name only when it
  changes.
- Alt+Shift+V, or /aboutthis, says when the sender joined the channel.
- /myquestion says whether anyone answered the last question you asked in
  the channel you are in, and goes to the answer.

### NEW IN 6.0

- /channel py goes to #python when only one of your channels or
  conversations has py in its name.
- A Speech tab choice, off at first: moving to a channel says how many new
  messages it has.
- A Keys tab choice, off at first: Tab finishes long words people used in
  the channel, such as kubern to kubernetes.

### NEW IN 5.7

- Control+Shift+1 and 2, or /betweenback and /betweennext, follow two
  people's conversation, on a message such as "erin: carol: yes".
- A Speech tab choice, off at first: "#python wakes up" when a channel talks
  after 10 minutes of quiet.
- Control+Shift+3, or /linkthis, puts the link in the message you are on in
  the typing box.

### NEW IN 5.4

- /lastgo bob goes to where bob last spoke, with your reading place on that
  message.
- Alt+Shift+V, or /aboutthis, says when whoever sent the message you are on
  is marked away.

### NEW IN 5.2

- A Speech tab choice, off at first: the typing click for every channel you
  are in, not only the one in front, with the channel's name.

### NEW IN 5.1

Fixes from a check of versions 4.69 to 5.0:
- The typing click keeps quiet in a channel set to speak nothing or only
  mentions, and for people you hushed.
- Shift+F4, Control+Shift+F11 and Control+F1 and F3 stay in the channel of
  the message you are on.
- An answer sent with /msg or /me counts for Control+F5 and /sincemine.
- The user guide names the commands for the older keys.

### NEW IN 5.0

- Alt+Shift+V, or /aboutthis, also says your note about whoever sent the
  message you are on, and their own voice.
- A Speech tab choice, off at first: hear your note about someone when they
  join a channel you are in.
- /personnote here says the notes for the people in the channel you are in.
- A Speech tab choice, off at first: when someone starts typing to you or in
  the channel you are in, just a click and their name.

### NEW IN 4.96

- /personvoice bob 2 has the second Windows voice speak bob's messages, so
  you know who is talking. /personvoice list says the voices.
- Control+Shift+F11, or /answeredby, goes to the next message answering the
  one you are on: the other way from Shift+F4.
- /notethis and words saves a note about whoever sent the message you are on.

### NEW IN 4.93

- A Keys tab choice, off at first: the reading keys skip messages
  /hidewords hides.
- /personnote bob met at the meetup keeps a note about someone, said the
  first time they talk. Shift+F12, or /notethis, says the note for whoever
  sent the message you are on.

### NEW IN 4.91

- An Away tab choice, off at first: coming back tells your channels why
  and how long you were away, such as "* Apple is back, has been sleeping
  for 2 hours and 15 minutes". Your own back wording can use {reason} and
  {time}.

### NEW IN 4.90

- Control+F5, or /unanswered, says the questions to you not answered yet.
- Shift+F1, or /talkers, says who spoke since the message you are on.
- A Keys tab choice, off at first: Enter in an empty typing box reads the
  next message.
- An Away tab choice, off at first: /away sleeping tells your channels
  "* Apple is now away: sleeping", and /away "* Apple is back". You can
  change both wordings.

### NEW IN 4.86

- Shift+F9, or /namethis, puts the name of whoever sent the message you are
  on where you are typing.
- Shift+F4, or /answered, goes to the message the one you are on answers.
- Alt+F3 and Alt+Shift+F3, or /askedback and /askednext, step through
  questions that name you or came privately.

### NEW IN 4.83

- Alt+F9, or /jointhis, joins the channel named in the message you are on.
- Control+F9, or /usethis, puts the words of the message you are on in the
  typing box.
- A Keys tab choice, off at first: Control+Backspace deletes the word
  before the cursor.

### NEW IN 4.80

- Alt+F11 and F12, or /gapback and /gapnext, step through messages that
  came after 10 minutes or more of quiet, where conversations start.
- Control+F1 and Control+F3, or /toback and /tonext, step through messages
  to whoever sent the one you are on, such as "bob: yes".
- A Keys tab choice, off at first: the reading keys say a quiet of 10
  minutes or more before a message.

### NEW IN 4.77

- Alt+F1 and F2, or /mineback and /minenext, step through the messages you
  sent.
- Alt+F5 and F6, or /actionback and /actionnext, step through actions,
  such as "* bob waves".
- Alt+F7 and F8, or /longback and /longnext, step through messages longer
  than 200 letters.

### NEW IN 4.74

- Shift+F5 and F6, or /tenback and /tennext, move 10 messages back or on.
- Shift+F7 and F8, or /firstback and /firstnext, step through the first
  thing each person has said, such as a newcomer's hello.
- A Keys tab choice, off at first: ask before sending the same message
  twice in a row.

### New in 4.71

- /ago at 14:00, or /ago at 3pm, goes to the first message from that time.
- Two Keys tab choices, off at first: the reading keys skip people you
  hushed, and you are asked before sending in a channel of more than 500
  people.

### New in 4.68

Two Keys tab choices, off at first:

- Shift+Enter sends what you typed as an action, as /me does.
- The reading keys say where each message is: "bob: hi. 12 of 40."

### New in 4.66

- Two Keys tab choices, off at first: new messages are not spoken while you
  read back (mentions still are), and Control+J goes to the first unread
  message instead of reading them all.
- Control+Shift+F4 and F5, or /opback and /opnext, step through messages
  from channel operators.

### New in 4.63

- On the Away tab, "Mark me back when I talk in a channel after /away", off
  at first.
- Control+Shift+F1 and F2, or /friendback and /friendnext, step through
  messages from people on your friends list.
- Control+Shift+F3, or /sincemine, goes to the first message since you last
  spoke in the channel you are in.
- Fixed: with "Put a message a channel refuses back in the typing box" on, a
  refused message could no longer be corrected with /fix.

### New in 4.60

- Alt+Shift+F1 and F2, or /linkback and /linknext, step through messages
  with links; Alt+Shift+U then opens one.
- Two Keys tab choices, off at first: put a message a channel refuses back
  in the typing box, and ask before sending a message that goes in several
  parts.

### New in 4.57

- Alt+Shift+F9, or /privatethis, talks privately with whoever sent the
  message you are on.
- On the Keys tab, the reading keys can skip very short messages, such as
  "ok" and "lol". Off at first.
- /forwardthis bob, or Alt+Shift+F11, sends the message you are on to bob,
  privately: "carol said in #python: are you there?"

### New in 4.54

- /amsg and a message sends it to every channel you are in on this server.
- Alt+Shift+F5 and F6, or /questionback and /questionnext, step through
  messages that end with a question mark.
- Alt+Shift+F7 and F8, or /speakerback and /speakernext, go back or on to
  where someone else starts talking.

### New in 4.51

Three Keys tab choices, all off at first:

- Ask before sending "join #python" without its slash; Enter again sends it.
- The reading keys skip messages from bots.
- The reading keys say how long ago each message came: "bob: hi. 5 minutes
  ago."

### New in 4.48

- On the Keys tab, "Suggest the closest command when I mistype one", off at
  first: /jion says "Unknown command /jion. Did you mean /join?"

### New in 4.47

Three Keys tab choices for the typing box, all off at first:

- Tab finishes channel names, #py to #python.
- Escape empties the typing box; Up brings it back.
- A warning when you address someone who is not in the channel.

### New in 4.44

Three Keys tab choices for the reading keys, all off at first:

- The message list follows them.
- "End of messages" says how many came while you were reading back.
- Each channel keeps its own reading place.

### New in 4.41

- Alt+Shift+Enter goes to the channel the message you are reading came from.
- A Keys tab setting, off at first, makes Alt+Shift+Y answer in that channel.

### New in 4.39

- Alt+Shift+G reads on from the message you are on to the newest.
- /ago 10m goes to the first message from 10 minutes ago.
- Alt+Shift+Z goes back to where you were reading before a jump.

### New in 4.36

- A Keys tab setting, off at first, keeps the reading keys in the channel you are in.
- Alt+Shift+U opens the link in the message you are reading.
- Alt+Shift+V tells you about whoever sent the message you are reading.

### New in 4.33

- Alt+Shift+X marks the message you are reading; Alt+Shift+J goes back to it.
- Alt+Shift+Y answers whoever sent the message you are reading.
- Alt+Shift+E copies the message you are reading.

### New in 4.30

- Alt+Shift+Home and End jump to the oldest or newest message.
- Control+Shift+Page Up and Down step through messages that name you.
- Alt+Shift+H, or /position, says where you are reading.

### New in 4.27

- Alt+Shift+Up and Down (or /follow) step through one person's messages.
- "Say a name only once" in a row, on the Speech tab, off at first.
- /topics lists every topic since you joined; Enter copies one.

### New in 4.24

- /countdown 10 counts down out loud, then says "Go!"
- /moon says the moon's phase and the next full or new moon.
- /morse hello plays words as Morse code beeps.

### New in 4.21

- /breathe: a calm breathing guide for a minute; /breathe stop ends it.

### New in 4.20

- "Say the time every hour", on the Notifications tab, off at first.
- /days 25 dec says how many days until a date.
- /pomodoro start: a focus timer, 25 minutes of work and 5 of break.

### New in 4.17

- /pc says how long the computer has been on, its memory and free space.
- /flip tosses a coin; /flip send sends it to the channel.
- /wifi says your Wi-Fi network and its signal.

### New in 4.14

- /battery says the battery level and whether it is charging.
- /volume says or changes the computer's volume: /volume 40, up, down,
  or mute.
- /slap bob: the old IRC trout, or your own words with /slap words.

### New in 4.11

- Alt+Shift+D reads your to-do list; Alt+Shift+I says where in the song.
- /media sleep 30m pauses your player after 30 minutes.
- /convert 5 km to miles converts units, with no internet.

### New in 4.8

- /media where says how far through the song or video you are.
- /media forward 30s and /media rewind 30s jump ahead or back.
- /todo: your own to-do list. /todo buy milk adds, /todo reads it, and
  /todo done 1 crosses one off.

### New in 4.5

- /songs says the last 10 songs heard, newest first.
- /media shuffle and /media repeat change those in your player.
- /until 17:00 says how long until a time; /until alone, until midnight.

### New in 4.2

- /nowplaying words changes what /nowplaying says instead of "is
  listening to".
- "Tell me when the song playing changes", on the Notifications tab,
  off at first: you hear each new song. Nothing is sent.
- Alt+Shift+K plays or pauses your player; Alt+Shift+Page Down and Page
  Up skip forward and back (/media pause, next and back).

### New in 3.99

- /nowplaying, or /np, says in the channel what you are playing in
  Spotify, YouTube, Apple Music, iTunes and others. Alt+Shift+N, or
  /nowplaying me, just tells you.

### New in 3.98

- /quietest says which of your channels have been quiet longest.

### New in 3.97

- Alt+Shift+A, or /sayagain, says the last thing said again.
- /awayfor 30m lunch marks you away, and back by yourself after 30
  minutes.
- /lastprivate says your last private message: who, when and what.
- Fixed: /rejoin gives a channel's password; /created no longer hides a
  later /mode; /waitfor follows a new nickname; /readall also clears the
  counts in the list of windows.

### New in 3.94

- /waitfor and a nickname tells you the next time they say something.
- /created says when the channel was made.
- /whosaid and a word says who last said it, how long ago, and what.

### New in 3.91

- /closeall closes every private conversation at once.
- /topwords says the words used most in the channel.
- /clear empties the message list of the window you are in; chat logs are
  kept.

### New in 3.88

- /random picks someone in the channel by chance.
- Alt+Shift+O, or /soundsoff, turns sounds off for 30 minutes (or as long
  as you say, such as /soundsoff 10m); they come back by themselves.

### New in 3.86

- Alt+Shift+T, or /clock, says the time and date.
- /rejoin leaves the channel you are in and joins it again.
- /ops says who the channel's operators are, and which are away.

### New in 3.83

- /topicwho says who set the channel's topic, and how long ago.
- /count and a word says how often it came up in the channel, and who said
  it most.
- /stopwatch starts timing, says how long, and /stopwatch stop stops it.

### New in 3.80

- Alt+Shift+B, or /back, goes back to the channel you were in before.
- A Speech tab setting says long runs of one letter shorter, such as
  loooool as lool.

### New in 3.78

- A Speech tab setting says /me actions without the star.
- A Keys tab setting lets Tab finish commands, such as /jo to /join.
- Alt+Shift+R, or /readall, marks every channel read.

### New in 3.75

- Stepping through messages from other people is now Alt+Shift+Left and
  Alt+Shift+Right, so Control+Left and Right jump by word in the typing box
  again.
- A sound for /me actions, such as "* bob waves": choose it on the Sounds
  tab, or with /sound me standard.

### New in 3.74

- Alt+Shift+M, or /mentioned, starts an answer to whoever last mentioned
  you in the channel.
- /awaylist says who in the channel is away.
- /uptime says how long the program and each server have been running.
- Fixed an error logged when a message came just as the program closed.

### New in 3.71

- /busiest says which of your channels are busiest right now.
- /whoami says your nickname, server, whether you are away, and your
  channels.
- /nicks bob says the nicknames bob has used.

### New in 3.68

- /letters bob_99 spells a nickname letter by letter.
- /ignore bob 1h ignores bob for an hour, then stops by itself.
- /joined says who joined or left the channel in the last 10 minutes.

### New in 3.65

- /snoozeall 30m speaks only mentions and private messages, in every
  channel, for 30 minutes.
- /from bob says bob's last 5 messages where you are.
- Alt+Shift+C, or /copylast, copies the newest message where you are.

### New in 3.62

- /typing says who is typing in the channel you are in.
- Alt+Shift+F and Alt+Shift+S, or /faster and /slower, change the speed of
  the program's own voice.
- /catchup says what was said in a channel while you were away from it.

### New in 3.59

- /lag says how long the server takes to answer.
- /calc 12*7+3 says the answer to a sum.
- /roll 2d6 rolls dice and /pick a, b or c picks one at random; add send to
  send the result to the channel.

### New in 3.56

- Alt+Shift+W, or /where, says where you are, and your choices for it.
- /oldtopic says the topic of the channel before it last changed.
- /pin makes a channel a favourite; Alt+Shift+P goes from one favourite to
  the next.

### New in 3.53

- /fix teh the corrects a word in what you just sent, by sending "*the".
- /active says who has spoken in the channel you are in, in the last 10
  minutes.
- Alt+Shift+Q, or /cite, puts the message you are on in the typing box, in
  quotes, to answer it.

### New in 3.50

- /snooze 30m speaks only mentions in the channel you are in for 30
  minutes, then speaks as before by itself.
- Up and Down can bring back only what you typed in the channel you are in:
  a setting on the Keys tab, off at first.
- Alt+Shift+L, or /length, says how long the message you are typing is.

### New in 3.47

- /seen bob says when bob was last around, what they did, and where they
  are now.
- /stats says how busy the channel you are in has been, and who said the
  most.

### New in 3.45

- /last bob says what bob last said, where, and how long ago.
- /hidewords spoiler, crypto hides channel messages with those words.
  /hidewords off stops.
- /channelnote and words saves a note for a channel, said when you join or
  go there. /channelnote off takes it away.

### New in 3.42

- /speakwords 40 says at most 40 words of a long new message, then "and
  more". /speakwords off says all of it.
- /personsound bob join: bob's channel messages play the join sound.
- "Say the title of web pages people link to" (Privacy tab, Alt+W), off at
  first. It asks each site for the page.

### New in 3.39

- /hush bob: bob's messages are shown but not spoken, unless bob mentions
  you. /unhush bob undoes it.
- "Say how many people are in a channel when I join it" (Speech tab, Alt+J),
  off at first.
- "Say a channel's topic when I move to it" (Speech tab, Alt+M), off at
  first.

### New in 3.36

- "While I am away, answer each private message once with my away message"
  (Away tab, Alt+R), off at first.
- Saved phrases: /phrase add and words, then Alt+Shift+1 to 9 put them in the
  typing box.
- /quiethours 22:00 7:00: quiet by itself every day between those times.
  Your name and private messages still get through.

### New in 3.33

- Control+Shift+F9, or /answer and words, sends them to whoever last sent
  you a private message, from anywhere.
- Control+Shift+F12, or /peek #python, says the last 3 messages there while
  you stay where you are.
- With "Keep reminders..." ticked (Window tab, Alt+V), /tell messages are
  kept when the program closes too.

### New in 3.30

- Control+Shift+F8, or /tell bob and a message, sends it to bob privately
  when they are next seen: joining, speaking, or changing to that nickname.
  /tell lists them, to cancel.
- Control+Shift+F7, or /channelvoice, gives the channel you are in a Windows
  voice of its own, and a speed: /channelvoice list says the voices, and
  /channelvoice off goes back.
- Export (Alt+X) in Shift+F11's saved messages, or /exportsaved, writes them,
  with your notes, to a text file.

### New in 3.27

- "Keep reminders and messages for later saved when the program closes"
  (Window tab, Alt+V), off at first. One that came due while it was closed is
  said when it starts; a message is not sent late.
- /remind at 15:30 call mum, at a time of day; /remind every 1h stretch,
  repeating until cancelled; /later at 9:00 and a message.
- "Keep half-typed text for each channel" (Window tab, Alt+X), off at first:
  move to another channel and your unfinished words stay with the one you
  left, and come back when you return.

### New in 3.24

- Words and names said another way: "ty = thank you" or "xX_dragon_Xx =
  dragon", on the Speech tab (Alt+Y) or with /sayas. Only speech changes;
  the messages keep the words as written. Empty at first.
- /remind 10m check the oven reminds you then. /later 5m and a message sends
  it then, where you are now. /reminders lists them, to cancel.
- Control+Shift+F6, or /channelwords and words, adds words that count as
  mentions only in the channel you are in.

### New in 3.21

- "Say (bot) after a bot's name" (Speech tab, Alt+O), off at first: on
  servers that mark bots (IRCv3), "helper (bot): Hello", and "bot" after
  them in the people list.
- "Say which channel a private message is about" (Speech tab, Alt+U), off at
  first: "Private message from bob, about #python: ...", when the sender's
  program says (IRCv3).
- Saved messages (Shift+F11): Note (Alt+N) adds a note of your own to one,
  and Find (Alt+F) shows only the ones with the words you type.

### New in 3.18

Four more IRCv3 choices, each off at first:

- "Register nicknames the server's own way" (Window tab, Alt+G): /register
  asks the server itself, on servers that can, instead of NickServ. If it
  sends a code, /verify and the code finishes.
- "Let me change my real name" (Window tab, Alt+N): /setname changes your
  real name while connected, and you hear when others change theirs.
- "Say when people sign in to or out of their accounts" (Speech tab, Alt+G)
  and "Say when someone invites another person to a channel you are in"
  (Speech tab, Alt+I).
- "Show people's profiles" (Window tab, Alt+P): Control+F12, or /profile and
  a name, says someone's pronouns, status, display name and homepage, and
  you hear when they change one. /myprofile says or sets yours. Also in the
  people list's menu.

### New in 3.14

- Control+F11, or /savemessage, saves the message you are on to keep.
  Shift+F11, or /saved, lists them, to copy or remove. Also in the message
  list's Applications key menu.
- "Say the server's warnings and notes" (Window tab, Alt+S), off at first:
  short lines a server sends when something failed, or with a warning or
  note (IRCv3), are shown and spoken.
- "Follow a channel when the server renames it" (Window tab, Alt+L), off at
  first: a renamed channel keeps its window, people and your choices, and
  you hear its new name (IRCv3).
- A deleted message is now changed in the window at the right moment, which
  could rarely upset the window before.

### New in 3.11

More for replies and reactions, each off at first:

- "Replies and reactions to my messages count as mentions" (Speech tab,
  Alt+R): heard in quiet mode, and listed by Control+M.
- Sounds for someone replying or reacting to your message: choose them on the
  Sounds tab, or put reply.wav and reaction.wav in a sound pack.
- Control+F2, or /thread: a message and every reply to it, in a window,
  oldest first. Enter replies to the one you are on.
- Reacting again with the same reaction takes it back, as does /unreact.

### New in 3.7

Replying, reacting and deleting, on servers that give messages IDs (IRCv3).
Each is off at first, with its own box on the Window tab of settings:

- Replies (Alt+R): a reply says whose message it answers. F2, or /reply,
  replies to the message you are on, or the newest one where you are typing.
- Reactions (Alt+A): someone reacting is said. Shift+F2, or /react, offers a
  list of reactions to choose from.
- Deleting (Alt+D): Control+Shift+Delete, or /deletemessage, deletes your
  message after asking, and a message someone deletes is replaced by
  "bob deleted this message".
In the message list, the Applications key gives a menu of the three.

### New in 3.4

- "Send long and pasted messages as one message, on servers that offer it"
  (Window tab, Alt+M), off at first. On servers with IRCv3 multiline, a long
  message or several pasted lines go out as one message, instead of
  several. Other people's messages of several lines come as one too, with
  a slash where each new line starts.

### New in 3.3

Three more safety choices:

- "Lock each server's commands sent after connecting, and channel passwords"
  (Privacy tab, Alt+O), off at first. Windows locks them before they are
  saved, as it already does server passwords. A backup leaves them out.
- /servercertificate says the whole fingerprint of the server's certificate,
  to check with its owner, and whether an authority vouches for it.
- Each release now has a checksums file. "CHECKING WHAT YOU DOWNLOADED" in
  the user guide says how to check the installer is the real one.

### New in 3.2

Two safety choices for each server, both off at first, in the server's window:

- "Sign in without sending my password" (Alt+H) uses SCRAM where the server
  offers it: the program and the server each prove they know your password,
  but it is never sent. Without SCRAM, it signs in the usual way and says so.
- "Accept this server's own certificate" (Alt+A), for small servers whose
  certificate nobody vouches for. It is remembered the first time, and the
  program refuses if it ever changes. /forgetcertificate forgets it.

### New in 3.1

- The program is on GitHub, so "Tell me when a new version is out" (on the
  Privacy tab, Alt+N) is now offered. It is off at first. Switched on, it
  asks GitHub once a day and tells you when a newer version is out, with the
  address of its page. It never downloads anything. /update asks now.

### New in 3.0

- The user guide now starts with four short lessons: your first five
  minutes, talking to someone privately, finding channels, and making it
  quieter. Everything else follows, to look up.
- A fresh review of all the code, and everything it found fixed:
  - Restoring a backup only keeps a saved password for a server with the

```
same address and account, and says how many scripts the backup has.
Scripts ask again before sending raw lines.
```

  - Operators and channel limits are read right on servers such as

```
Libera, and Control+R never changes a topic you did not change.
```

  - A flood of lines, from a server or a direct chat, can no longer

```
freeze the program.
```

  - REGAIN only sends your password once the server has signed you in.
- The installer is not signed, so Windows may say "Windows protected your
  PC" the first time: choose "More info", then "Run anyway".

### New in 2.12

- Control+B and Control+G (/bold and /colour) put bold and colours in what
  you type.
- A setting, off at first, says other people's formatting, such as
  [bold: important], instead of leaving it out (Speech tab).

### New in 2.11

- Speak with: choose NVDA, JAWS, Narrator, ZoomText, System Access or a
  Windows voice, with its voice and speed (Speech tab). Automatic, as before,
  at first.
- Braille: what is said can also go to the braille display (off at first).

### New in 2.10

- Back up and restore your settings, sounds, scripts and spelling words:
  /backup and /restore, or the Servers tab of settings.
- Portable mode: an empty portable.txt beside SimpleIRC.exe keeps everything
  in a SimpleIRC-data folder beside it, for a USB stick.

### New in 2.9

- Bouncers (ZNC and soju), with a setting that is off at first (Window tab):
  played-back messages shown quietly as history, ZNC's *status as server
  messages, and /bouncer to add soju's networks as servers of their own.
- Fixed: after many windows had been opened, a shortcut key could stop
  working.

### New in 2.8

- Control+R, or /channelsettings: the channel's topic, modes and bans in one
  window, which operators can change.
- The people list's menu can ban someone, or kick them with a reason; both
  ask first. /ban name bans them.
- A setting, off at first, to show the menu's operator choices only where
  you are an operator (Window tab).

### New in 2.7

- Control+Enter, or /addline, keeps the line you typed so you can type the
  next; Enter sends them all.
- Settings, both off at first: ask before sending several pasted lines (Window
  tab), and say how many parts a long message was sent in (Speech tab).

### New in 2.6

- Control+E, or /channelnoise, for each channel: show all joins, leaves and
  nickname changes, only those of people who talked in the last 10 minutes,
  or none. Not on all, a netsplit is one line each way.

### New in 2.5

- Control+M, or /missed: every mention and private message since the program
  started, newest first. Enter goes to that place and line; Alt+C clears it.
- A setting (Away tab, off at first): when you are marked back, hear how many
  mentions and private messages you missed while away.

### New in 2.4

- Control+I, or /info name: who someone is, in a small window, one fact a
  line, with buttons to talk privately, ask their client, add them as a
  friend, or ignore them. On a name in the people list, it is that person.
- A setting (Window tab, off at first) gives /whois the same window.

### New in 2.3

- Second-choice nicknames for each server, tried in turn if yours is in use.
- Channel passwords: #secret password in a server's channels, and /join
  #secret password offers to remember it.
- Commands to send after connecting, for each server.
- If someone has your nickname, the program can ask NickServ to give it back
  (off at first).

### New in 2.2

- The first start offers a list of networks, each with a few words about it,
  and then that network's own channel to start in, or none.
- Settings, Servers tab: Add from the list of networks (Alt+W).
- /register, or File, Register your nickname: registers your nickname with
  NickServ, and saves the password so you are signed in by yourself.

### New in 2.1

- Control+K finds anything the program can do by name: type a few words, and
  each match is read with its key. Enter does it. Also /actions, and in the
  File menu.

### New in 2.0

- An installer: SimpleIRC-2.0-setup.exe installs for everyone or only for
  you, adds Simple IRC Client and its user guide to the Start menu, and a
  desktop shortcut if you tick it. Uninstall it from Installed apps; your
  settings are kept unless you choose to remove them. The zip is still there,
  to run without installing.
- An update check, ready for when there is somewhere for it to ask. It is not
  offered in this copy yet.

### New in 1.11

- Sound packs, second version. New sounds for your own message, a notice, an
  invite, being kicked, and a file or direct chat offered to you; they play
  what played before until you choose them. The Sounds tab lists every sound
  and plays each as you move to it. Control+F7 and Control+F8 make the pack
  quieter or louder. Control+F6 makes the channel you are in play every sound,
  quieter, only mentions, or none. A pack can be a zip file in the sounds
  folder, unpacked for you.

### New in 1.10

- Spelling in the typing box: switch on "Check spelling of what I type" on
  the Speech tab of settings. Then Control+D says the misspelt words in what
  you have typed, and Control+D again offers spellings for the word you are
  on; Enter puts one in, and Alt+A adds the word to your own words. Nicknames,
  channels and web addresses never count. It uses the spell checker built
  into Windows, in your Windows language. Off at first.

### New in 1.9

- Reading the chat logs in the program: Control+O lists them, newest first,
  and Enter opens one to read line by line. Control+F there searches every
  log, and Enter on a result opens that day at that line.

### New in 1.8

- Auto-away: on the Away tab of settings, choose how many minutes without
  using the computer before you are marked away on every server, and the
  message. You are marked back as soon as you use the computer. Off at first.

### New in 1.7

- Resuming file transfers: a file that stops part way is kept, and if the
  same person offers it again, Control+Shift+Y carries on from where it
  stopped. Files you send can be carried on too.

### New in 1.6

- A Notifications tab in settings, each choice off until you switch it on:
  a Windows notification for mentions and private messages while another
  program is in front (who and where, not what was said, unless you choose);
  flashing the taskbar button; and keeping running in the system tray when
  the window is closed.

### New in 1.5

- A friends list: /notify add bob, and you hear when bob comes online and
  goes offline on that server. F4 says who on your list is online. The
  people list's menu has "Tell me when they come and go". A new Friends tab
  in settings shows and changes the list for each server.
- The two checkboxes under the typing box, Speak new messages and Speak your
  own messages, are now in settings, on the Speech tab. Alt+S and Alt+W still
  switch them, and Speak new messages is now remembered next time.
- Settings are grouped by what they are about, in nine tabs: Servers,
  Speech, Window, Keys, Sounds, Friends, Scripts, Privacy and DCC. The
  IRCv3 tab is gone; each of its switches is on the tab it belongs with.

### New in 1.4

- The channel list: F11, or /list, gets the server's channels. Type in the
  search box to narrow them by name and topic, then Enter joins one.

### New in 1.3

- Double-clicking a name in the people list talks privately with them. Enter
  can too, if you choose that in settings, on the Window tab.

### New in 1.2

- File transfers and direct chats (DCC), off until you switch them on in
  settings, as the other person learns your computer's address. /dcc send
  name, or Control+Shift+F, offers someone a file; /dcc chat name offers to
  talk directly. Offers to you are spoken, and nothing is taken until you
  press Control+Shift+Y. F12 lists what is going on. Received files go in
  Downloads\SimpleIRC, under a safe name, never replacing a file. Never used
  through a proxy such as Tor. Settings has a DCC tab for it, with the
  folder for received files, the ports to use, and your address.

### New in 1.1

- Asking people things (CTCP): /version name, /ping name and /time name, or
  /ctcp name and any request. Control+Shift+V asks which client someone uses,
  Control+Shift+H pings them, and the people list's menu has both. Their
  answers are spoken in plain words, such as "bob answered your ping in 0.42
  seconds".

### New in 1.0, since version 44

- SimpleIRC.exe: a single file that runs without Python installed.
- The first start asks for your nickname. It used to start as "Apple" in a
  test channel; now, without a choice, you are a guest such as Guest4821, in
  no channel until you join one.
- What is sent to the server as your user name and real name now comes from
  your nickname, instead of always "apple".
- Nicknames are checked as you type them, with a sentence saying what is
  allowed, instead of the server refusing them later.
- A security review of the newest features: a server can no longer make the
  program use ever more memory by sending endless new names.
- A user guide ([USER-GUIDE.md](USER-GUIDE.md)), the MIT licence ([LICENSE.txt](LICENSE.txt)), and the
  licences of everything it is built with ([THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt)).
- Tested on Python 3.13, 3.14 and 3.15 for anyone running it from the source
  code; 3.13 is now the oldest it supports.

## Known limits

- Windows only.
- Sound packs are a first version and may change.
- Sending a file or offering a chat needs the other person to be able to
  connect to you. Behind a home router, that only works if the router lets
  them in: choose ports on the DCC tab of settings and open them on the
  router. Receiving usually works either way. Resuming a broken transfer
  is not supported yet.
