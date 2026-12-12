# Simple IRC Client 9.5: user guide

Simple IRC Client is an accessible IRC chat program for Windows and macOS.
It works with NVDA on Windows and VoiceOver or a macOS voice on macOS. New messages are spoken as they arrive, everything
has a hotkey, and every hotkey is also a command you can type.

Use the heading navigation in your Markdown reader or search to move between sections.

It has two parts. Part one is four short lessons, to read in order the first
time: they take you from installing the program to talking in a channel. Part
two, after them, explains everything in detail, to look things up later.

## Part one: learning it

### Your first five minutes

1. Install it. Run SimpleIRC-9.5-setup.exe and press Enter on each page; the
   choices it starts with are fine. At the end it starts the program.
   Windows may first say "Windows protected your PC", because the installer
   is not signed by a company Windows knows. Choose "More info", then
   "Run anyway". On macOS, extract the ZIP in Finder and open `SimpleIRC.app`.

2. Choose your nickname. The program asks for the name people will see you
   as. Type one, such as your first name and a number, and press Enter. If
   the name is already taken on the network, you are told, and given another.

3. Choose a network. A list of IRC networks comes up, each with a few words
   about it. Libera.Chat is chosen at first, and is a good place to start.
   Press Enter.

4. Choose a channel. A channel is a room for one subject, and its name starts
   with #. The program offers the network's own help channel, such as
   #libera. Press Enter to take it. In a few seconds you hear that you are
   connected, then that you have joined.

5. Listen. Everything people say in the channel is spoken as it arrives. If
   it is too much at once, Alt+S stops the speaking, and Alt+S again starts it.

6. Say hello. You are in the typing box. Type  hello  and press Enter. Your
   message goes to everyone in the channel.

7. Hear it again. Control+1 says the newest message again, Control+2 the one
   before it, up to Control+9. To go through everything slowly, press Alt+M
   for the message list and arrow up and down; Alt+T brings you back to the
   typing box.

8. Ask the program. F1 says the most useful keys. Control+K finds anything the
   program can do: type a word or two, such as "join", arrow down, and press
   Enter.

To leave, use Alt+F4 on Windows or Command+Q on macOS. Next time it connects you to the same
place on its own.

### Talking to someone privately

A private conversation is just you and one other person; nobody else in the
channel sees it.

1. Start it. Press Control+Shift+Q. The typing box now has "/query " in it.
   Type the person's nickname after it, and press Enter. You hear "Now
   talking privately with" and their name.

2. Talk. Everything you type now goes only to them. Their answers start with
   "Private message from" and their name, so you know it is just for you.

3. Go back to the channel. Type  /channel #libera  (or your channel's name)
   and press Enter. Part of the name is enough when only one of yours has
   it, such as /channel lib. Control+Shift+L tells you every channel and
   private conversation you have, and which one your typing goes to.

4. End it. Type  /close  in the private conversation, or press
   Control+Shift+X, then Enter.

When someone else writes to you privately, you hear it, with a sound, even if
you are talking in a channel. To answer, start a private conversation with
them as in step 1. If you missed it, Control+M lists every private message
and every time someone said your name, newest first; arrow to one and press
Enter to go there.

To send someone one quick message without starting a conversation, type
/msg, their nickname and the message, such as:  /msg bob thanks!

To say the same thing in every channel you are in on a server, type /amsg
and the message, such as:  /amsg back in 5 minutes
It goes to each channel, not to private conversations, and you hear "Sent to
3 channels."

### Finding channels

Each network has thousands of channels. To find some about what you like:

1. Press F11. After a moment the network's list of channels comes up, and you
   are in a search box.

2. Type a word, such as  python  or  music . Only channels with that word in
   their name or their description stay in the list.

3. Press Down to go to the list. The busiest channels are first. Each says its
   name, how many people are in it, and what it is about.

4. Press Enter on one to join it. You are now talking there.

Some servers list made-up channels to someone who has just connected, such
as "Fake channel for confusing spambots", to stop spam bots, and the real
list only after a minute or two. These are left out, and you hear how many,
with a reminder to press Refresh from the server (Alt+R) a little later.

If you already know a channel's name, press Control+Shift+J, type the name
after "/join ", such as #python, and press Enter. To leave the channel you are
in, press Control+Shift+P and Enter.

To be put back in your channels each time you start the program, open
settings with Control+comma, and on the Servers tab choose your server and
Edit; its channels box lists them, separated by commas.

### Making it quieter

A busy channel can speak more than you want to hear. From the smallest step
to the biggest:

- Hide the comings and goings. Control+E in a channel goes through: show
  every join, leave and nickname change; only those of people who talked
  recently; or none.

- Words that matter in one channel. Control+Shift+F6, or /channelwords and
  words separated by commas, adds words that count as mentions only in the
  channel you are in, such as your project's name in #work. They are heard in
  quiet mode and when a channel speaks only mentions. /channelwords says them,
  /channelwords remove and a word takes one away, and /channelwords off takes
  them all away.

- Quieten one channel. Control+Shift+B, in that channel, goes through: speak
  everything, only times someone says your name, or nothing. The messages are
  still there to read with Alt+M. /speak friends, typed, speaks only people
  on your friends list there, and messages that name you; Control+Shift+B
  goes on from it to everything.

- Quiet mode everywhere. Open settings with Control+comma. On the Speech tab,
  tick "Quiet mode" (Alt+Q there). Then only your name, private messages and
  important notices are spoken.

- Say less of long messages. /speakwords 40 says at most the first 40 words
  of a new message, then "and more". The message list has all of it, and
  Control+1 reads the latest in full. /speakwords off says all of it again.

- Quiet hours. /quiethours 22:00 7:00 makes it quiet by itself every day
  between those times: as quiet mode, and the sounds of ordinary messages and
  joins do not play either. Your name and private messages still get through.
  Times can be like 10pm and 7am too. /quiethours says the hours and whether
  it is quiet now, and /quiethours off takes them away.

- Stop speaking. Alt+S switches all speaking off, and on again.

- Fewer sounds. On the Sounds tab of settings you can switch sounds off, and
  Control+F7 and Control+F8 make them quieter and louder.

If someone is unkind, type /ignore and their nickname, such as /ignore bob.
You no longer hear or see them. /unignore bob undoes it. To ignore them
only for a while, add a time: /ignore bob 1h ignores bob for an hour, then
stops by itself (closing the program stops it too). If you only want
them quiet, /hush bob still shows bob's messages but does not speak them or
play their sound, unless bob mentions you; private messages from bob are
still spoken. /hush on its own says who is hushed, and /unhush bob undoes it.
To hush them only for a while, add a time: /hush bob 30m hushes bob for 30
minutes, then they are spoken again by themselves (closing the program stops
it too).

To keep out a subject instead of a person, /hidewords spoiler, crypto hides
channel messages with any of those words, matched whole, in any case: they
are not shown or spoken. A message that mentions you, and a private message,
still are. /hidewords says the words, and /hidewords off stops.
"The reading keys skip messages /hidewords hides" (Keys tab, Alt+6), off at
first: without it, Alt+Shift+Left and Right still read them.

/last bob says what bob last said, where, and how long ago, looking on the
server you are on first. /lastgo bob goes there: to that channel, with your
reading place on bob's message, so the reading keys go on from there;
Alt+Shift+Z goes back. /seen bob says when bob was last around and what
they did: joined, left, quit, spoke, or changed nickname; and which of your
channels they are in now. /stats says how busy the channel you are in has
been since the program started: how many messages, from how many people, and
the three who said the most.

To quieten a channel for a while, /snooze 30m speaks only messages that
mention you in the channel you are in, for 30 minutes (up to a day); then it
speaks as before by itself. /snooze says whether it is snoozed and until
when, and /snooze off wakes it now. Unlike /speak, it is not kept.

Alt+Shift+L, or /length, says how many characters are in the typing box and
how many more fit before the message is sent in two parts.

To fix a typo in what you just sent, /fix teh the sends "*the" to the same
place, the usual way to correct a word on IRC. It checks that your last
message there had "teh" in it; /fix the sends "*the" without checking.

To have a typo you often make fixed before it is sent, /autofix teh = the
changes teh to the in every message you send, matched whole, so "tehran" is
left alone; "Teh" becomes "The". /autofix on its own lists your fixes, and
/autofix remove teh takes one away. Commands are left as you typed them,
but actions, with /me or Shift+Enter, are fixed too. An action never gets
the capital letter the Keys tab can add, as it follows your name.

Alt+Shift+Q, or /cite, puts the message you are on in the message list, or
else the newest one where you are, in the typing box in quotes, so you can
answer it with its words in front.

/active says who has spoken in the channel you are in during the last 10
minutes, and how many messages each, busiest first. /active 1h looks back an
hour.

Alt+Shift+W, or /where, says where you are: the channel or conversation, its
server, how many people are in it, and anything you set for it, such as
snoozed, what is spoken, a note, or a favourite.

/oldtopic says what the topic of the channel you are in was before it last
changed, who changed it, and how long ago.

/topics lists every topic the channel you are in has had since you joined,
newest first, with who set each one and how long ago, such as "bob, 3
minutes ago: Welcome". The one it had when you joined is last. Enter on
one copies it.

To follow one person in a busy channel, Alt+Shift+Up goes to the message
before from the same person as the message you are on, and Alt+Shift+Down
to the one after; if you are on none, it starts from the newest. They share
your place with Alt+Shift+Left and Right, so you can step to someone with
those, then follow them. /follow and /follow next do the same.

Alt+Shift+Home jumps to the oldest message from other people that is kept,
and Alt+Shift+End to the newest; Alt+Shift+Left and Right then go on from
there. /oldest and /newest do the same.

Control+Shift+Page Up goes to the message before the one you are on that
names you, or is private, and Control+Shift+Page Down to the one after. Your
place moves there, so Alt+Shift+Left and Right then read what was said
around it. /mentionback and /mentionnext do the same.

Alt+Shift+F5 and F6, or /questionback and /questionnext, do the same for
messages that end with a question mark, so you can find what people asked.
Alt+F3 and Alt+Shift+F3, or /askedback and /askednext, find only the
questions that name you or came privately, so you can answer them.
Control+F5, or /unanswered, says how many of them you have not answered yet,
and from whom: "2 questions to you not answered yet, from carol and dave."
One counts until you speak where it was asked.

The other way round, /myquestion is about the last question you asked in
the channel you are in: "No one has answered yet", or who answered by
starting a message with your name, which becomes your reading place.

Shift+F1, or /talkers, says who spoke after the message you are on, busiest
first: "Since here: bob 5, carol 3." It helps you choose whether to read on.

Alt+Shift+F1 and F2, or /linkback and /linknext, do the same for messages
with a web address in them. Alt+Shift+U then opens it.

Control+Shift+F1 and F2, or /friendback and /friendnext, do the same for
messages from people on your friends list.

Control+Shift+F4 and F5, or /opback and /opnext, do the same for messages
from the channel's operators, such as rules and announcements.

Shift+F7 and F8, or /firstback and /firstnext, do the same for the first
thing each person has said since the program started, such as a newcomer's
hello.

Shift+F5 and F6, or /tenback and /tennext, move your reading place 10
messages back or on, to skim a long stretch quickly.

Alt+F5 and F6, or /actionback and /actionnext, do the same for actions,
such as "* bob waves". Alt+F7 and F8, or /longback and /longnext, do the
same for messages longer than 200 letters, where the real content often is.

Alt+F1 and F2, or /mineback and /minenext, step through the messages you
sent, to check how you worded something. Your own messages are kept among
all the printed lines, so Control+Up and Down go on from there.

Alt+F11 and F12, or /gapback and /gapnext, step through the messages that
came after 10 minutes or more of quiet in their channel or conversation,
where a new conversation often starts.

Control+F1 and Control+F3, or /toback and /tonext, step through the
messages that start with the name of whoever sent the message you are on,
such as "bob: yes", to follow what people said back to them. They keep
following that person as you go.

Control+Shift+F3, or /sincemine, goes to the first message after the last
thing you said in the channel or conversation you are in: "3 since you last
spoke. bob: I agree". Alt+Shift+Right then reads on.

Alt+Shift+F8, or /speakernext, skips the rest of the messages in a row from
the person you are on, to where someone else starts talking. Alt+Shift+F7,
or /speakerback, goes back to where the person before started.

Alt+Shift+H, or /position, says where you are reading: "Message 12 of 40,
from bob, 14:05:32, 3 minutes ago." After Control+Up or Down it counts lines
instead.

These act on the message your reading place is on (the one Alt+Shift+Left
and Right reached), or the newest if you have not stepped back:

- Alt+Shift+X, or /mark, marks it; Alt+Shift+J, or /gomark, goes back to it
  later, and Alt+Shift+Left and Right go on from there.
- Alt+Shift+Y, or /answerthis, puts "bob: " in the typing box for whoever
  sent it, so you can answer. It is sent where you are typing.
- Alt+Shift+E, or /copythis, copies it.
- Control+F9, or /usethis, puts its words in the typing box, without who
  said them, to send on or change. What you had typed is kept: Up brings
  it back.
- Alt+F9, or /jointhis, joins the channel it names, such as "come to
  #python-help". If it names several, you hear them, and the first is joined.
- Shift+F9, or /namethis, puts the name of whoever sent it where the cursor
  is in the typing box, partway through what you are typing.
- Shift+F4, or /answered: on a message starting with a name, such as
  "carol: bob: yes", goes to bob's last message before it, the one it answers.
- Control+Shift+F11, or /answeredby, goes the other way: to the next message
  that starts with the name of whoever sent this one, such as "erin: carol:
  yes" after carol's question.
- Control+Shift+1 and 2, or /betweenback and /betweennext: on a message such
  as "erin: carol: yes", step through only erin's and carol's messages in
  that channel, skipping everyone else, to follow their conversation.
- Alt+Shift+U, or /openthis, opens its link in your browser, with the same
  checks as Control+L. If it has more than one, /openthis 2 opens the second.
- Control+Shift+3, or /linkthis, puts its link in the typing box, where the
  cursor is, to share or talk about; /linkthis 2 puts its second link.
- Alt+Shift+V, or /aboutthis, tells you about whoever sent it: whether they
  are still in the channel, and how many of the kept messages are theirs;
  then your note about them and their own voice, if they have them. It
  starts with "bob is marked away" when the server says they are, and says
  when they joined the channel, if the program saw them join.
- Alt+Shift+F9, or /privatethis, talks privately with whoever sent it, on
  its server.
- Alt+Shift+F11 puts /forwardthis in the typing box: add a name and press
  Enter, and the message goes to them privately, as "carol said in #python:
  are you there?"

Alt+Shift+G, or /readon, reads every message after the one you are on, up
to the newest, one after another; any key stops it. Your place ends on the
newest.

/ago and how long, such as /ago 10m or /ago 1h, moves your reading place to
the first message from that long ago, and Alt+Shift+Left and Right go on
from there. /ago at and a time of day, such as /ago at 14:00 or /ago at
3pm, goes to the first message from then; a time still to come today means
yesterday.

Alt+Shift+Z, or /return, goes back to where you were reading before a jump
(Alt+Shift+Home or End, Alt+Shift+J, Control+Shift+Page Up or Down, or
/ago). Press it again to go back to where the jump took you.

Alt+Shift+Enter, or /gothere, takes you to the channel or conversation the
message you are on came from, so you can type there. On the Keys tab,
"Alt+Shift+Y answers in the message's own channel" (Alt+Y), off at first,
makes Alt+Shift+Y go there too before it puts the name in the typing box.

The reading keys step through messages from every channel, mixed together.
On the Keys tab of Settings, "Alt+Shift+Left, Right and the other reading
keys stay in the channel I am in" (Alt+H), off at first, makes them skip
messages from anywhere but the channel or conversation you are in.

Three more Keys tab choices for the reading keys, all off at first:

- "The message list follows the reading keys" (Alt+F): the message you hear
  is selected in the message list (Alt+M), so the keys for the line you are
  on there, such as reacting or saving, act on it.
- "Say how many messages came while I was reading back" (Alt+W): stepping
  past the newest says "End of messages. 3 came while you were reading."
- "Each channel keeps its own reading place, when the reading keys stay in
  it" (Alt+K): with "stay in the channel I am in" ticked too, going to
  another channel and back carries on from where you were in each.
- "The reading keys skip messages from bots" (Alt+B): Alt+Shift+Left and
  Right pass over messages from bots, on servers that mark them.
- "The reading keys say how long ago each message came" (Alt+G): you hear
  "bob: hi. 5 minutes ago."
- "The reading keys skip very short messages, such as ok and lol" (Alt+O):
  messages of 3 characters or fewer are passed over.
- "Do not speak new messages while I am reading back; mentions still are"
  (Alt+D): while your reading place is on an older message, new messages
  are shown but not spoken. Messages that name you, and private messages,
  still are. Stepping past the newest says how many came.
- "Control+J goes to the first unread message, to read on at my own pace"
  (Alt+J): Control+J puts your reading place on the first new message where
  it takes you, and says it, instead of reading them all. Alt+Shift+Right
  then reads on.
- "The reading keys say exactly where each message is, such as 12 of 40"
  (Alt+X): you hear "bob: hi. 12 of 40." With "how long ago" ticked too,
  both are said.
- "The reading keys skip people I hushed with /hush" (Alt+Q): their
  messages are passed over, as well as not being spoken when they come.
- "The reading keys say a quiet of 10 minutes or more before a message"
  (Alt+3): you hear "dave: anyone around?. After 39 minutes of quiet."

Favourite channels: /pin makes the channel or conversation you are in a
favourite, /unpin stops, and /pinned lists them. Alt+Shift+P, or
/pinned next, goes to your next favourite that is open, skipping the rest.
Favourites are kept, and follow a channel the server renames.

/lag asks the server for an answer and says how long it took, in
milliseconds, and how long you have been connected.

/calc and a sum, such as /calc 12*7+3, says the answer. You can use + - * /,
x for times, ^ for powers, % and brackets. /calc send 12*7 puts "12*7 = 84"
in the typing box instead.

/roll 2d6 rolls two six-sided dice and says what came up and the total;
/roll on its own rolls one, and /roll d20+3 adds 3. /pick pizza, pasta or
salad picks one at random. Neither sends anything unless you put send after
the command, such as /roll send 2d6, which sends the result to the channel.

/typing says who is typing in the channel or conversation you are in right
now. Only servers that share typing (IRCv3) say so.

On the Speech tab, "When someone starts typing to me or in the channel I am
in, just a click and their name" (Alt+1), off at first: you hear a short click
and "bob", instead of "bob is typing to you". It also tells you about the
channel you are in, which is otherwise only said by /typing. It is not put in
the message list, and quiet mode and quiet hours keep it quiet. A sound pack
can have its own typing.wav, or /sound typing off keeps only the name.
"The typing click for every channel I am in, not only the one in front, with
its name" (Speech tab, Alt+3), off at first, also clicks for your other
channels, saying "bob, #python". It needs the click choice (Alt+1) ticked.

"Say #python wakes up when a channel talks after 10 minutes of quiet"
(Speech tab, Alt+4), off at first: the first message after a quiet spell in
a channel comes with "#python wakes up." Your own messages count as talking,
but never wake it.

"When I move to a channel, say how many new messages it has" (Speech tab,
Alt+5), off at first: after "Now talking in #python" you hear "12 new
messages", and how many mention you. Control+J already says this itself.

Alt+Shift+F, or /faster, makes the program's own Windows voice a step
faster, and Alt+Shift+S, or /slower, a step slower; the speed is kept, as
on the Speech tab. A screen reader keeps its own speed.

/catchup says what was said in the channel you are in while you were last
away from it: how long, how many messages, from whom, and how many mentioned
you.

/snoozeall 30m snoozes every channel, on every server, at once: only
messages that mention you, and private messages, are spoken until the time
is up. /snoozeall says until when, and /snoozeall off wakes them all.

/from bob says bob's last 5 messages in the channel or conversation you are
in, oldest first; /from bob 10 says more, up to 20.

Alt+Shift+C, or /copylast, copies the newest message where you are to the
clipboard; /copylast 3 copies the last three, one to a line.

/letters bob_99 spells a nickname, or any word, letter by letter: "b, o, b,
underscore, 9, 9". It says capitals, and names signs such as underscore,
dash and bar.

/joined says who joined, left or quit the channel you are in during the last
10 minutes, oldest first; /joined 1h looks back an hour.

/busiest says which of your channels have had the most messages in the last
10 minutes, busiest first; /busiest 1h looks back an hour.

/quietest is the opposite: it says which of your channels have been quiet
longest, up to five, each with how long since anyone spoke there. A channel
no one has spoken in since the program started comes first.

/whoami says your nickname, which server you are on, whether you are marked
away, and your channels; and your nickname on each other connected server.

/nicks bob says the nicknames bob has used since the program started, in
order: "bob, then bob_away, then bobby".

Alt+Shift+M, or /mentioned, puts "bob: " in the typing box for the last
person who mentioned you in the channel you are in, so you can answer.
Control+Shift+4, or /namelast, does it for whoever last spoke there, mention
or not: "bob: " in an empty typing box, or just the name where the cursor is.

Control+Shift+5, or /shareclient, puts a message about this program in the
typing box: "This client is the latest version of Simple IRC, version 9.1
by" your nickname, and the GitHub address of the newest release. Change it
if you like, and Enter sends it.

/awaylist says who in the channel you are in is marked away, on servers that
tell you.

/uptime says how long the program has been open, how long each server has
been connected, and how many messages have come in.

Alt+Shift+R, or /readall, marks every channel and conversation read, on
every server, at once: the unread counts are cleared, as going to each one
would.

On the Speech tab, "Say /me actions without the star" (Alt+K) says
"* bob waves" as "bob waves". The star is still shown. It is off at first.

On the Keys tab, "Tab finishes commands as well as names" (Alt+C) finishes
/jo to /join when you press Tab; Tab again gives the next command starting
the same. It is off at first.

Three more Keys tab choices for the typing box, all off at first:

- "Tab finishes channel names too" (Alt+N): #py and Tab gives #python, from
  the channels you are in first, then the ones /list found. Tab again gives
  the next.
- "Tab finishes long words people used in the channel" (Alt+7): kubern and
  Tab gives kubernetes, from words of 5 letters or more said in the channel
  you are in, newest first, once you have typed 3 letters. Names come first.
- "Escape empties the typing box" (Alt+E): what you had typed is not lost:
  Up brings it back.
- "Warn when I address someone who is not in the channel" (Alt+A): after you
  send "bob: hi", you hear "bob is not in #test." if bob has been seen on the
  server but is not in the channel now. The message is still sent.

"Suggest the closest command when I mistype one" (Keys tab, Alt+M), off at
first: /jion says "Unknown command /jion. Did you mean /join?" When two are
close, you hear both. Nothing is run for you; type it again.

"Ask before sending a message that looks like a command without its slash"
(Keys tab, Alt+S), off at first: send "join #python" and you hear "That
looks like the /join command. Press Enter again to send it as a message."
It stays in the typing box, so you can put the slash in front instead. It
asks when the first word is a command on its own or before a channel name,
and for msg, nick, query, whois and notice before anything.

Two more Keys tab choices for sending, both off at first:

- "Put a message a channel refuses back in the typing box" (Alt+U): when a
  channel will not take your message, for example because only people with
  voice may talk, you hear "#python did not take your message: Cannot send
  to channel. It is back in the typing box." If you have typed something
  else since, it is left alone, and Up brings the message back.
- "Ask before sending a message that goes in several parts" (Alt+V): a
  message too long for one line says "That will be sent in 3 parts. Press
  Enter again to send it." It stays in the typing box until you do.

"Ask before sending the same message twice in a row" (Keys tab, Alt+2), off
at first: sending exactly what you just sent in the same place says "You
just sent that. Press Enter again to send it again."

"Control+Backspace deletes the word before the cursor" (Keys tab, Alt+4),
off at first: you hear "Deleted friend." Left off, Windows puts an
invisible character in the box instead, as before.

"Enter in an empty typing box reads the next message" (Keys tab, Alt+5), off
at first: with nothing typed, Enter reads on as Alt+Shift+Right does, so you
can read on with one key without leaving the typing box.

"Shift+Enter sends what I typed as an action, as /me does" (Keys tab,
Alt+I), off at first: type "waves" and press Shift+Enter, and it goes out
as "* Apple waves". A line starting with / is left alone.

"Wait before sending a message (3 seconds, or /sendwait), so Escape can take
it back" (Keys tab, Alt+9), off at first: Enter says "Sending. Escape takes
it back.", and the message goes 3 seconds later. /sendwait 5 makes it 5
seconds, from 1 to 10, and /sendwait on its own says how long. Escape, or /takeback, puts it back in the
typing box instead. Pressing Enter on another message sends the waiting one
at once. Commands, starting with /, are never kept waiting. If you move to
another channel before it goes, it is not sent, and comes back to the typing
box.

"Start the messages I send with a capital letter" (Keys tab, Alt+1), off at
first: "hello all" goes out as "Hello all". A message that starts with a web
address is left alone.

"Ask before sending in a channel of more than 500 people" (Keys tab,
Alt+Z), off at first: you hear "#python has 1500 people. Press Enter again
to send it." It stays in the typing box until you do.

Alt+Shift+B, or /back, goes back to the channel or conversation you were in
just before this one. Press it again and you are back where you started, so
it switches between two places.

On the Speech tab, "Say long runs of one letter shorter" (Alt+X) says
"loooool" as "lool" and "!!!!!!" as "!!": four or more of one letter or
mark are said as two. Numbers are left alone, and the message is still
shown as written. It is off at first.

Also on the Speech tab, "Say words written in capitals in ordinary letters,
such as I AM SO HAPPY" (Alt+8), off at first: two or more words in a row in
capitals are said in small letters, so NVDA does not spell short ones out.
A single word, such as USB, is left alone, and the message is still shown
as written.

Also on the Speech tab, "Say a name only once when the same person sends
several messages in a row" (Alt+Z), off at first. With it ticked, you hear
"carol: hi", then just "how are you" and "still me" while carol goes on
in the same place. The name comes back as soon as someone else speaks, or
anything else is shown, such as someone joining. /me actions always say
the name, and the messages are still shown with it.

"Say a channel's name only when it changes" (Speech tab, Alt+6), off at
first, does the same for channels: in several channels, you hear "python,
bob: hi", then just "carol: yes" while messages stay in #python. The name
comes back when a message comes from another channel or something else is
said. The message list still shows it every time.

/topicwho says who set the topic of the channel you are in, and how long
ago, as the server told it when you joined, or as you saw it change.

/count and a word, such as /count apple, says how many times the word came
up in the latest messages in the channel you are in (up to 200, since the
program started), and who said it most. Whole words only: pineapple is not
apple.

/stopwatch starts a stopwatch. /stopwatch again says how long it has run,
and /stopwatch stop says how long and stops it.

Alt+Shift+T, or /clock, says the time and date, such as "3:42 PM, Thursday
10 December".

/until and a time, such as /until 17:00, /until 5pm or /until 5:30 pm, says
how long until then: "2 hours and 15 minutes until 5:00 PM", or "tomorrow"
if that time has passed today. /until on its own says how long until
midnight.

### Your to-do list

/todo and words, such as /todo buy milk, adds them to a to-do list of your
own, kept between runs. /todo on its own reads the list, numbered: "2 things
to do: 1, buy milk; 2, call the bank." /todo done 1 crosses off number 1,
and /todo done all empties the list. It holds up to 50. Alt+Shift+D reads
the list, the same as /todo.

### Converting units

/convert 5 km to miles says "5 kilometres is 3.11 miles", with no internet.
It knows length (mm, cm, m, km, inches, feet, yards, miles), weight (mg, g,
kg, tonnes, ounces, pounds, stone), volume (ml, cl, litres, teaspoons,
tablespoons, fluid ounces, cups, pints, quarts, gallons; the US ones), speed
(m/s, km/h, mph, knots) and temperature (c, f, k). Short or long names both
work, and "in" as well as "to": /convert 70 f in c.

BATTERY AND THE COMPUTER'S VOLUME

/battery says your battery level and whether it is charging, such as
"Battery 64 percent, charging", and how long is left when Windows knows. A
computer with no battery says so.

/volume says the whole computer's volume, out of 100, and whether it is
muted. /volume 40 sets it to 40, /volume up and /volume down change it by
10, and /volume mute turns the sound off, or back on. This is the volume of
your speakers or headphones, for everything: the volume of this program's
own sounds is /soundvolume.

SLAP

/slap bob sends the old IRC joke to the channel you are in, as an action:
"* Apple slaps bob around a bit with a large trout". /slap words and your
own words changes it, such as /slap words gives {nick} a cookie: {nick} is
where the name goes, or else it goes at the end. /slap words on its own
says the words, and /slap words off goes back to the trout.

### The computer, a coin, and the Wi-Fi

/pc says how long the computer has been on since it last started, how much
of its memory is used, and how much space is free on the drive Windows is
on: "On for 3 days and 4 hours, since it last started. Memory 62 percent
used, of 16 GB. Drive C has 120 GB free, of 476 GB."

/flip tosses a coin and says heads or tails, just to you. /flip send sends
it to the channel, as /roll send does: "flipped a coin: heads".

/wifi says which Wi-Fi network you are on and how strong its signal is:
"Connected to HomeNet, signal 84 percent." On a cable, or with no Wi-Fi,
it says you are not on Wi-Fi. Newer Windows only tells programs the network
with location turned on for apps; if it is off, /wifi says where to turn
it on.

### Time, dates and a focus timer

With "Say the time every hour" ticked on the Notifications tab of settings
(Alt+T there, off at first), the program says the time on the hour: "It is
3 PM." It stays quiet in your quiet hours and in quiet mode.

/days 25 dec says how many days until then: "15 days until Friday 25
December, or 2 weeks and 1 day." A date already gone this year means next
year's. Dec 25, 25/12 (day first) and 25 december 2027 work too, and /days
on its own counts to the end of the year.

/pomodoro start is a focus timer: 25 minutes of work, then a 5-minute
break, again and again, with the notify sound and a word at each change.
/pomodoro 50 10 uses your own minutes. /pomodoro on its own says how long
is left and how many rounds are done, and /pomodoro stop ends it.

/breathe is a calm breathing guide for one minute: it says "Breathe in",
"Hold" and "Breathe out", 4 seconds each, and "Done. Well breathed." at
the end. /breathe 3 goes on for three minutes (up to 10), and /breathe stop
ends it early.

### Countdown, moon and morse

/countdown 10 counts down out loud, a number a second, then plays the notify
sound and says "Go!" From 1 to 60; /countdown alone counts from 10, and
/countdown stop ends it early.

/moon says tonight's moon: its phase, how much of it is lit, and when the
next full or new moon is: "Waxing gibbous, 78 percent lit. Full moon in 4
days." It is worked out on your computer; nothing is asked of the internet.

/morse hello plays the words as Morse code beeps, in the background, so you
can carry on. Letters, numbers and some punctuation have codes; anything
else is left out. /morse stop ends it early.

/rejoin leaves the channel you are in and joins it again straight away,
such as when a channel seems stuck.

/ops says who the operators are in the channel you are in (half-operators,
admins and owners count too), and which of them are away.

/random picks one person in the channel you are in by chance, such as for a
game or a giveaway. It never picks you.

/closeall closes every private conversation at once, on every server. Your
channels, and any direct chats, stay open.

/topwords says the five words used most in the latest messages in the
channel you are in (up to 200, since the program started), leaving out
little words such as "the" and "and", names, and web addresses.

/clear empties the message list of the window you are in, when it has got
long. Your chat logs are kept, and new messages show as usual.

/waitfor bob tells you, with the friends sound, the next time bob says
anything on that server, in a channel or privately. It tells you once.
/waitfor on its own says who you are waiting for, and /waitfor stop stops.

/created says when the channel you are in was made, such as "#python was
made 12 years ago, on 3 March 2014". The first time, it asks the server.

/whosaid and a word, such as /whosaid apple, says the latest message in the
channel you are in with that word in it: who, how long ago, and what they
said. It looks at the latest 200 messages since the program started.

Alt+Shift+A, or /sayagain, says the last thing the program said again,
whatever it was: an answer to a command, a message or a notice.

/awayfor 30m lunch marks you away with the reason "lunch", and marks you
back by yourself after 30 minutes. Without a reason it says "Away". /away
on its own brings you back sooner.

"Mark me away when I lock the computer, and back when I unlock it" (Away tab
of settings, Alt+L there), off at first: Windows+L marks you away on every
server within 5 seconds, with your away message, and unlocking marks you
back. A server you marked away yourself with /away is left alone.

"Mark me back when I talk in a channel after /away" (Away tab of settings,
Alt+T there), off at first: once you send a message in a channel or
conversation, you are marked back, as /away on its own does.

"Tell my channels when I go away or come back with /away" (Away tab, Alt+N
there), off at first: /away sleeping shows "* Apple is now away: sleeping"
in every channel you are in on that server, and /away on its own shows
"* Apple is back". /awayfor does it too. Being marked away by yourself after
some minutes without using the computer never does, so your channels are
not filled when you step away. Below the box, you can change both wordings,
what comes after your name; {reason} is replaced by your reason.

"When I come back, also say why and how long I was away" (Away tab, Alt+H
there), off at first: /away on its own shows "* Apple is back, has been
sleeping for 2 hours and 15 minutes". Your own back wording can use {reason}
and {time} too, such as "is back after {time}".

/lastprivate says the last private message you got: who sent it, how long
ago, and what it said. Control+Shift+F9 then answers it.

### Now playing

/nowplaying, or /np, says in the channel you are in what you are playing,
as an action, such as "* Apple is listening to Song by Artist on YouTube".
It works with Spotify, YouTube in a browser, Apple Music, iTunes, VLC and
other players, since they all tell Windows what they play. In a browser it
names the site, such as YouTube, when that tab is the one showing. If
nothing is playing, or it is paused, nothing is sent.

Alt+Shift+N, or /nowplaying me, just tells you what is playing, and where,
and sends nothing. Nothing about what you play ever leaves your computer
unless you type /nowplaying.

/nowplaying words and your own words changes what it says instead of "is
listening to", such as /nowplaying words is jamming to. Put {song} where
the song goes if it is not at the end: /nowplaying words plays {song} loud.
/nowplaying words on its own says the words; /nowplaying words off goes back.

With "Tell me when the song playing changes" ticked on the Notifications
tab of settings (Alt+P there, off at first), the program looks every 5
seconds and tells you when a new song or video starts: "Now playing: Song
by Artist, on Spotify." It only tells you, and sends nothing. The same song
going on again after a pause is not said.

Control your player without leaving the chat, in whichever player Windows
says is in use:

```
Alt+Shift+K             play or pause (/media pause)
Alt+Shift+Page Down     the next song (/media next)
Alt+Shift+Page Up       the song before (/media back)
```

After each you hear what is playing now.

/media shuffle turns shuffle on or off, and /media repeat goes from repeat
off, to repeat all, to repeat this song, and back to off. You hear how it is
set now. Not every player lets other programs change these: YouTube in a
browser does not, and some music players may not. When one does not, you
hear so.

/songs says the last 10 songs heard since the program started, newest
first, each with how long ago, so you can find one after it has finished.
A song is kept when /nowplaying, /media, or "Tell me when the song playing
changes" hears it.

/media where says how far through the song or video you are: "1:23 of
3:45, playing in Spotify." /media forward 30s jumps ahead 30 seconds, and
/media rewind 30s jumps back; on their own they jump 10 seconds, and 1m is
a minute. After a jump you hear where you are now. A player that does not
say how long a song is cannot jump, and you hear so. Alt+Shift+I says where
you are, the same as /media where.

/media sleep 30m pauses your player after 30 minutes, for falling asleep to
music; 1h is an hour. /media sleep on its own says how long is left, and
/media sleep off stops it. When the time is up it only pauses: a player
already paused stays paused.

Up and Down in the typing box bring back what you typed before. On the Keys
tab of Settings, "Up and Down in the typing box bring back only what I typed
in the channel I am in" (Alt+T) keeps a list for each channel instead.
"Remember what I typed after the program closes, for Up and Down" (Keys
tab, Alt+0), off at first, keeps the last 100 lines for next time.
Commands that can carry a password or a private message, such as /msg,
/nickserv, /identify, /join, /mode and /quote, are never kept, nor is any
line with the word password in it, nor anything typed in a conversation
with NickServ or another service whose name ends in serv. Untick it and the kept lines are forgotten
when you close the program.

That is all you need to start. Part two explains each of these in more
detail, and everything else the program can do.

## Part two: everything in detail

### Starting it

Run SimpleIRC-9.5-setup.exe to install it. It asks whether to install for
everyone on the computer (Windows asks you to allow that) or only for you,
and whether to put a shortcut on the desktop. Afterwards Simple IRC Client is
in the Start menu, with its user guide. To uninstall it, use Installed apps in
Windows settings; it asks whether to remove your settings too, and the answer
at first is No.

Or run SimpleIRC.exe from the zip, without installing. Either way it needs
nothing else installed; NVDA is used if it is running, and the program still
works without it.

The first time, it asks for your nickname: the name people see you as. Type
one and press Enter. A nickname can use letters, digits and _ - [ ] \ ` ^ { } |
and cannot start with a digit or a dash. If you press Escape, you are given a
guest name such as Guest4821, and you can change it later.

Then it offers a list of networks, each with a few words about it:
Libera.Chat (chosen at first), OFTC, Rizon, DALnet, EsperNet and hackint.
Arrow to one and press Enter. Next it offers that network's own channel, such
as #libera, to start in: Enter takes it, or clear the box for none. Escape on
the list keeps Libera.Chat, in no channel. To join a channel later, type /join
and its name, such as:  /join #python

Your settings are kept in the SimpleIRC folder inside your AppData folder, not
next to the program, so a new version keeps them.

### The window

There are two places to be:

```
Alt+M      the message list: everything that has happened, newest at the bottom
Alt+T      the typing box: type a message and press Enter to send it
```

A line starting with / is a command, such as /join #python. Anything else is a
message to the channel or person you are talking to.

New messages are spoken as they arrive. Alt+S turns that on and off, and it
is remembered next time (it is also in settings, on the Speech tab).
F1, or /help, says the most useful keys. /keys lists every key.

Key help: Control+Shift+6, or /keyhelp, turns it on. Then each key you press
says what it does, such as "Control+Shift+4: Put the name of whoever last
spoke here in the typing box", instead of doing it, like NVDA's own input
help (Insert+1). Escape, or Control+Shift+6 again, turns it off. Alt+F4
still closes the window.

/whatsnew says what is new in the version you have, from the release notes
that come with the program.

The commands for the older keys, to type instead (release 5.1):
- Reading: /speech (Alt+S) and /speakown (Alt+W) turn speaking on or off;
  /repeat 1 to 9 (Control+1 to 9) and /repeat mention (Control+0) repeat
  messages; /when (Control+T) says when the line you are on arrived.
- Finding: /find (Control+F), /findnext (F3) and /findprevious (Shift+F3).
- Moving: /jump (Control+J) goes to the first channel with new messages;
  /unread (Control+U) says which have them; /window next and /window previous
  (Control+Tab and Control+Shift+Tab), /window and a number (Alt+1 to 9) and
  /windows (Alt+0) for separate windows; /nextserver and /previousserver
  (Control+Page Down and Page Up), and /server and a name, for servers.
- Links: /links (Control+L) lists them, /copylink (Control+Shift+C) copies the
  newest, and /openlink (Control+Shift+O) opens it.
- Windows: /people (Control+N) lists who is in the channel, /settings opens
  settings, /logs opens the chat logs folder, and /soundpack (F6) lists the
  sound packs; /soundpack next changes to the next.
- Scripts: /scripts lists them, /load and /unload and a script's name, /reload
  (F5) loads them all again, /timers lists script timers (/timers off stops
  them), and /scriptraw lists the scripts you let send raw lines.

Control+K, or /actions, finds anything the program can do. Type a few words,
such as "sound louder" or "join", and the list below narrows to what matches,
each with its key, such as "Make the sound pack louder, Control+F8". Down
goes to the list; Enter does the one chosen (the first, until you choose
another). One that needs more, such as joining a channel, is put in the
typing box for you to finish. It is also in the File menu.

### Hearing messages again

```
Control+1 to 9          repeat the latest messages (1 is the newest)
Alt+Shift+A             say the last thing said again (/sayagain)
Alt+Shift+N             hear what is playing (/nowplaying me)
Alt+Shift+K             play or pause your player (/media pause)
Alt+Shift+Page Down, Up the next or previous song (/media next, back)
Alt+Shift+I             how far through the song (/media where)
Alt+Shift+D             read your to-do list (/todo)
Control+0               repeat the last time someone mentioned you
Control+Up and Down     step through everything printed, without moving
Alt+Shift+Left, Right   step through messages from other people only
Alt+Shift+Up, Down      step through messages from the same person as
                        the one you are on (/follow, /follow next)
Alt+Shift+Home, End     the oldest or newest message (/oldest, /newest)
Control+Shift+Page Up, Page Down
                        step through messages that name you
                        (/mentionback, /mentionnext)
Alt+Shift+F1, F2        step through messages with links (/linkback, /linknext)
Control+Shift+F1, F2    step through messages from friends (/friendback, /friendnext)
Control+Shift+F3        the first message since you last spoke here (/sincemine)
Control+Shift+F4, F5    step through operators' messages (/opback, /opnext)
Alt+Shift+F5, F6        step through questions (/questionback, /questionnext)
Alt+Shift+F7, F8        back or on to where someone else starts talking
                        (/speakerback, /speakernext)
Alt+Shift+H             where you are reading (/position)
Alt+Shift+X, J          mark the message you are on, go back to it
                        (/mark, /gomark)
Alt+Shift+Y             answer whoever sent it (/answerthis)
Alt+Shift+E             copy it (/copythis)
Alt+Shift+U             open its link (/openthis)
Alt+Shift+V             about whoever sent it (/aboutthis)
Alt+Shift+F9            talk privately with whoever sent it (/privatethis)
Alt+Shift+F11           pass it on to someone privately (/forwardthis name)
Alt+Shift+G             read on from there to the newest (/readon)
Alt+Shift+Z             back to where you were before a jump (/return)
Alt+Shift+Enter         go to the channel it came from (/gothere)
                        (Control+Left and Right jump by word, as usual)
Control+F               find in the messages; F3 and Shift+F3 find again
Control+T               when the line you are on arrived
Control+O               read your chat logs, newest first (/readlog); Enter
                        opens one, and Control+F there searches every log
Control+D               the misspelt words in what you have typed (/spell),
                        once spell checking is on (Speech tab); Control+D
                        again offers spellings for the word you are on,
                        Enter puts one in, Alt+A adds the word to yours
Control+U               what is unread, and where
Control+J               go to where there is something unread, and hear it
Control+E               in a busy channel, go through: show all joins,
                        leaves and nickname changes; only those of people
                        who talked there in the last 10 minutes; or none
                        (/channelnoise; on its own it says which). Not on
                        "all", a netsplit is one line, "Netsplit: 43 people
                        left". Hidden lines are still there with
                        Control+Up and Down.
Control+Enter           keep the line you typed and type the next; Enter
                        sends them all, one message each, and Escape throws
                        the kept lines away (/addline)
Control+R               the channel's settings: its topic, its modes as
                        tick boxes (invite only, moderated, no messages
                        from outside, only operators change the topic,
                        secret), a key and a limit on people, and its bans,
                        exceptions and invite list with Remove buttons.
                        You can change them if you are an operator there;
                        nothing is sent until OK (/channelsettings)
Control+B               in the typing box, start or end bold; you hear
                        "Bold on" or "Bold off" (/bold)
Control+G               choose a colour for what you type next, from a
                        list, or end it (/colour red, /colour off)
Control+M               what you missed: every mention and private message
                        since the program started, newest first, such as
                        "bob in #python, 3 minutes ago: Apple, are you
                        there?" Enter goes to that place and that line;
                        Alt+C clears the list (/missed; also in the File menu)
```

    Control+1 to 9          repeat the latest messages (1 is the newest)
    Alt+Shift+A             say the last thing said again (/sayagain)
    Alt+Shift+N             hear what is playing (/nowplaying me)
    Alt+Shift+K             play or pause your player (/media pause)
    Alt+Shift+Page Down, Up the next or previous song (/media next, back)
    Alt+Shift+I             how far through the song (/media where)
    Alt+Shift+D             read your to-do list (/todo)
    Control+0               repeat the last time someone mentioned you
    Control+Up and Down     step through everything printed, without moving
    Alt+Shift+Left, Right   step through messages from other people only
    Alt+Shift+Up, Down      step through messages from the same person as
                            the one you are on (/follow, /follow next)
    Alt+Shift+Home, End     the oldest or newest message (/oldest, /newest)
    Control+Shift+Page Up, Page Down
                            step through messages that name you
                            (/mentionback, /mentionnext)
    Alt+Shift+F1, F2        step through messages with links (/linkback, /linknext)
    Control+Shift+F1, F2    step through messages from friends (/friendback, /friendnext)
    Control+Shift+F3        the first message since you last spoke here (/sincemine)
    Control+Shift+F4, F5    step through operators' messages (/opback, /opnext)
    Shift+F5, F6            10 messages back or on (/tenback, /tennext)
    Shift+F7, F8            each person's first message (/firstback, /firstnext)
    Alt+F1, F2              your own messages (/mineback, /minenext)
    Alt+F5, F6              actions, such as * bob waves (/actionback, /actionnext)
    Alt+F7, F8              long messages (/longback, /longnext)
    Alt+F11, F12            messages after 10 minutes of quiet (/gapback, /gapnext)
    Control+F1, F3          messages to whoever sent this one (/toback, /tonext)
    Alt+Shift+F5, F6        step through questions (/questionback, /questionnext)
    Alt+F3, Alt+Shift+F3    questions to you (/askedback, /askednext)
    Control+F5              the questions to you not answered yet (/unanswered)
    Shift+F1                who spoke since the message you are on (/talkers)
    Shift+F12               your note for whoever sent it (/notethis)
    Alt+Shift+F7, F8        back or on to where someone else starts talking
                            (/speakerback, /speakernext)
    Alt+Shift+H             where you are reading (/position)
    Alt+Shift+X, J          mark the message you are on, go back to it
                            (/mark, /gomark)
    Alt+Shift+Y             answer whoever sent it (/answerthis)
    Alt+Shift+E             copy it (/copythis)
    Control+F9              put its words in the typing box (/usethis)
    Alt+F9                  join the channel it names (/jointhis)
    Shift+F9                their name where you are typing (/namethis)
    Shift+F4                the message it answers (/answered)
    Control+Shift+F11       the next message answering it (/answeredby)
    Control+Shift+1, 2      back or on through two people's conversation
                            (/betweenback, /betweennext)
    Alt+Shift+U             open its link (/openthis)
    Control+Shift+3         its link to the typing box (/linkthis)
    Control+Shift+4         the last talker's name to the typing box (/namelast)
    Control+Shift+5         a message about this program (/shareclient)
    Control+Shift+6         key help: keys say what they do, Escape stops (/keyhelp)
    Control+Shift+7         the emoji list (/emoji)
    Alt+Shift+V             about whoever sent it (/aboutthis)
    Alt+Shift+F9            talk privately with whoever sent it (/privatethis)
    Alt+Shift+F11           pass it on to someone privately (/forwardthis name)
    Alt+Shift+G             read on from there to the newest (/readon)
    Alt+Shift+Z             back to where you were before a jump (/return)
    Alt+Shift+Enter         go to the channel it came from (/gothere)
                            (Control+Left and Right jump by word, as usual)
    Control+F               find in the messages; F3 and Shift+F3 find again
    Control+T               when the line you are on arrived
    Control+O               read your chat logs, newest first (/readlog); Enter
                            opens one, and Control+F there searches every log
    Control+D               the misspelt words in what you have typed (/spell),
                            once spell checking is on (Speech tab); Control+D
                            again offers spellings for the word you are on,
                            Enter puts one in, Alt+A adds the word to yours
    Control+U               what is unread, and where
    Control+J               go to where there is something unread, and hear it
    Control+E               in a busy channel, go through: show all joins,
                            leaves and nickname changes; only those of people
                            who talked there in the last 10 minutes; or none
                            (/channelnoise; on its own it says which). Not on
                            "all", a netsplit is one line, "Netsplit: 43 people
                            left". Hidden lines are still there with
                            Control+Up and Down.
    Control+Enter           keep the line you typed and type the next; Enter
                            sends them all, one message each, and Escape throws
                            the kept lines away (/addline)
    Control+R               the channel's settings: its topic, its modes as
                            tick boxes (invite only, moderated, no messages
                            from outside, only operators change the topic,
                            secret), a key and a limit on people, and its bans,
                            exceptions and invite list with Remove buttons.
                            You can change them if you are an operator there;
                            nothing is sent until OK (/channelsettings)
    Control+B               in the typing box, start or end bold; you hear
                            "Bold on" or "Bold off" (/bold)
    Control+G               choose a colour for what you type next, from a
                            list, or end it (/colour red, /colour off)
    Control+M               what you missed: every mention and private message
                            since the program started, newest first, such as
                            "bob in #python, 3 minutes ago: Apple, are you
                            there?" Enter goes to that place and that line;
                            Alt+C clears the list (/missed; also in the File menu)


## TALKING

    /join #channel          join a channel (Control+Shift+J starts it for you)
    F11                     find channels: the server's list, to search and join (/list)
    /part                   leave the channel you are in
    /channel name           talk in another channel you are in
    /msg name text          a private message
    /query name             talk privately with someone
    /me waves               an action: "* yourname waves"
    /nick newname           change your nickname
    /away reason            say you are away; /away on its own says you are back
                            (settings, Away tab: be marked away by yourself after
                            some minutes without using the computer, and back as
                            soon as you use it again, or while the computer is
                            locked, if you tick that; and, if you tick it there,
                            when you are back it says "While you were away: 3
                            mentions and 2 private messages. Control M to read
                            them.")
    Tab                     finish the nickname you have started typing; with
                            "Tab finishes commands" on the Keys tab, /jo to /join
    Up and Down             what you typed before

Control+Shift and a letter puts the start of a command in the typing box for
you to finish: J join, P part, M msg, E me, Q query, X close, W whois, N nick,
A away, I invite, K kick, G ignore, U unignore, R reconnect, D disconnect,
V version, H ping, F send a file.

The channel list (F11) has a search box first: type words, and only channels
with all of them in the name or topic stay. Down goes to the list, busiest
first, and Enter joins. /list python opens it already searched.

### People

```
Control+N               who is in the channel
/whois name             who someone is
Control+I               who someone is, in a window (/info name)
/version name           which client they use (Control+Shift+V)
/ping name              how long their answer takes to come back (Control+Shift+H)
/time name              the time where they are
/ctcp name request      ask anything else, such as /ctcp bob clientinfo
```

Their answers are spoken. In a private conversation, you can leave out the
name. Other people's programs can ask yours the same things; that can be
switched off in settings, on the Privacy tab.

```
/ignore name            hide someone's messages; /unignore name to stop
/ignore name 1h         the same, for an hour
/hush name              show someone's messages without speaking them; /unhush name to stop
/notify add name        your friends list: hear when they come online and go offline
F4                      who on your friends list is online (/notify)
```

In settings, on the Window tab, you can have the people list beside the
messages all the time (Alt+I there). Then Alt+P goes to it, and the
Applications key on a name gives a menu of what you can do. Double-clicking
a name talks privately with them, as Control+Q does. Enter puts the name in
the typing box, unless you choose on the Window tab (Alt+E there) for Enter
to talk privately with them instead. "The people list says my note about
someone after their name" (Window tab, Alt+1), off at first, reads "bob,
note: met at the meetup" for people you have a /personnote about.

"Ask before closing when something is not sent yet" (Window tab, Alt+2), off
at first: closing the program while there are words in the typing box, lines
kept with Control+Enter, a message waiting to be sent, or a file still being
sent or received asks "Close anyway?" first. No, the first choice, keeps the
program open.

"When the program starts, go back to the channel or private chat I was in
when I closed it" (Window tab, Alt+3), off at first: closing keeps the
server and the channel or private conversation you were in, and the next
start puts that server in front and goes there once it connects, joining
the channel if it is not one of the server's channels. A direct chat (DCC)
is not kept.

If you are an operator, the menu can also make someone an operator, give
them voice, kick them, kick them with a reason (it asks the reason), or ban
them (it asks first; /ban name does the same). To have these choices only
in channels where you are an operator, tick "In the people list's menu,
show operator choices only where you are an operator" on the Window tab
of settings (Alt+O there).

Control+I on a name in the people list, or anywhere else and then a
nickname, opens a small window once the server answers: their nickname,
real name, the account they are signed in with, the channels you share,
how long they have been idle, whether they are away and why, and whether
their connection is secure, one to a line. Arrow through them. Buttons:
Talk privately (Alt+T), Ask their client (Alt+C), Add as a friend (Alt+F)
and Ignore (Alt+I). Escape closes it. /whois and Control+Shift+W still
answer in the messages, unless you tick, on the Window tab of settings,
"Answer /whois and Control+Shift+W in the who-is window" (Alt+W there).

A long message is split at a space into as many messages as the server
needs. Tick "Say how many parts a long message of yours was sent in" on
the Speech tab of settings (Alt+P there) to hear "Sent in 3 parts".

Pasting text of several lines into the typing box puts in only the first
line, unless you tick "Ask before sending several pasted lines" on the
Window tab (Alt+K there). Then it asks "Send 12 lines to #python?", with
the lines to arrow through, and Send (Alt+S), Send as one line (Alt+O) and
Cancel. Pasted lines are always sent as messages, even one starting with a
slash, and at a pace that does not get you thrown off for flooding.

"Send long and pasted messages as one message, on servers that offer it"
(Window tab, Alt+M there), off at first, uses IRCv3 multiline. A long
message, pasted lines you choose to send, and lines kept with Control+Enter
then go out together, and other people's programs that know about it show
one message. Programs that do not still see separate lines. Where the server
does not offer it, or the message is too big for it, they go the old way.
With it on, other people's messages of several lines also come as one, and
each new line in them is shown and spoken as a slash, such as
"bob: first line / second line".

### Replying, reacting and deleting

On servers that give each message an ID (IRCv3, such as irc.ergo.chat), you
can reply to one message, react to one, and delete your own. Each is off at
first, with its own box on the Window tab of settings.

The message you act on is the line you are on in the message list (Alt+M).
From the typing box, it is the newest message where you are typing: someone
else's to reply or react to, or your own to delete. In the message list, the
Applications key gives a menu of the three.

"Show which message a message replies to, and let me reply to one" (Alt+R).
A reply says whose message it answers, such as "bob, replying to carol: yes",
or "replying to you". F2, or /reply, says which message you are replying to;
type your reply and press Enter. Only that next message is a reply.
/reply off stops, and /reply and some text replies at once.

"Show reactions to messages, and let me react to one" (Alt+A). Someone
reacting is said, such as "bob reacted 👍 to your message: hello". Shift+F2,
or /react, offers a list: thumbs up, heart, laughing and more. /react and a
reaction, such as /react 👍, sends it straight away. The list ends with
"Other emoji", which opens the emoji list (Control+Shift+7) for any emoji,
and /react and a name, such as /react fire, sends the best match.

"Let me delete my messages, and say when someone deletes one" (Alt+D).
Control+Shift+Delete, or /deletemessage, deletes your message after asking;
/deletemessage and a reason gives one. When someone deletes a message, it is
replaced in the list by "bob deleted this message", and that is said. Your
own messages only have IDs when "Show your messages as the server sends them
back" (echo) is also ticked, so tick that too. Deleting is not a promise that
nobody saw it: programs that do not know about it still show the message.

Control+F2, or /thread, shows the conversation a message belongs to: it, and
every reply to it or to its replies, oldest first, in a window. Each says
whom it answers when that is not the one just before it. Enter, or Reply
(Alt+R), replies to the one you are on; Escape closes it. It needs replies
ticked, and shows what the program has seen since it started.

Reacting again with a reaction you already gave takes it back; in the list
Shift+F2 offers, yours say "yours, choose it to take it back". /unreact takes
back your latest reaction to the message, and /unreact and a reaction that
one. When someone takes theirs back, you hear "bob took back 👍".

"Replies and reactions to my messages count as mentions" (Speech tab, Alt+R),
off at first: they are then spoken in quiet mode, play the mention sound,
are listed by Control+M, and are said in notifications. Like everything
about your own messages here, it needs echo ticked.

### Saved messages

Control+F11, or /savemessage, saves the line you are on in the message list
(Alt+M) to keep; from the typing box, it saves the newest line. You hear
"Saved" and the start of it. It works on any line, on any server. It is
also in the message list's Applications key menu, "Save this message".

Shift+F11, or /saved, lists your saved messages, newest first, each with
where it was and when you saved it. Copy (Alt+C, or Enter) puts the one you
are on on the clipboard; Remove (Alt+R, or Delete) takes it off the list;
Escape closes it. They are kept between visits, in saved_messages.json, and
go into a backup with your settings.

Note (Alt+N) gives the message you are on a note of your own, such as "ask
bob about this". The note is read with it in the list. Leave the note empty
to take it away. Find (Alt+F), after the list, shows only the messages that
have every word you type, in the message, its note or where it was. Clear
the box to see them all again.

Export (Alt+X) writes the messages the list shows, newest first, with their
notes, where they were and when, to a text file you choose; Documents is
offered first. With Find, only the ones it shows. /exportsaved does the same
for all of them, and /exportsaved and a file name writes them there without
asking; a name without a folder is in Documents.

THE SERVER'S WARNINGS AND NOTES

Some newer servers send short lines of their own when something could not be
done, or with a warning or a note (IRCv3 FAIL, WARN and NOTE). They are not
shown at first. Tick "Say the server's warnings and notes" on the Window tab
(Alt+S there), and they are shown and spoken, such as "The server could not
do NICK: That nickname is reserved." or "Server note: Restarting in ten
minutes." A message that could not be deleted is always said.

### When a server renames a channel

Some servers can give a channel a new name. Tick "Follow a channel when the
server renames it" on the Window tab (Alt+L there), and you hear "#old is now
called #new", and the channel keeps everything under its new name: you are
still in it, with its people, unread messages, topic and window. Your saved
channels for the server, and your speech, sounds and joins-and-leaves
choices for it, move to the new name too, and you hear that they did.
Unticked, the server makes it look as if you left the old channel and joined
the new one, as before.

PEOPLE'S PROFILES, REAL NAMES AND ACCOUNTS

Each of these is off at first, and works only on servers that offer it (IRCv3).

Profiles: tick "Show people's profiles" on the Window tab (Alt+P there).
Then Control+F12, or /profile and a name, says someone's profile in one line,
such as "bob: pronouns he/him; status Gone fishing." It has their display
name, pronouns, status and homepage, where they set them. Control+F12 uses the
name you are on in the people list, or the person you are talking to
privately, or asks whose. The people list's menu has it too, "Their profile".
When someone you share a channel with changes theirs, you hear it.
/myprofile says yours. /myprofile pronouns she/her sets your pronouns, and the
same with status, name or homepage sets those. A key with nothing after it,
such as /myprofile status, clears it.

Real names: tick "Let me change my real name" on the Window tab (Alt+N).
Then /setname and words changes your real name while you are connected, and
you hear when someone in your channels changes theirs. Next time you connect
it is your nickname again, as always.

Signing in and invites: on the Speech tab, "Say when people sign in to or out
of their accounts" (Alt+G) says when someone in your channels signs in or out.
"Say when someone invites another person to a channel you are in" (Alt+I) says
"bob invited ann to #channel". Invites to you are said either way.

Bots: on the Speech tab, "Say (bot) after a bot's name" (Alt+O) says "helper
(bot): Hello" for messages and notices from bots, on servers that mark them,
and the people list says "bot" after them.

Which channel a private message is about: on the Speech tab, "Say which
channel a private message is about" (Alt+U). Some programs say which channel
someone was in when they wrote to you privately; you then hear "Private
message from bob, about #python: did you see that?".

### Joining and moving between channels

A note of your own for a channel: /channelnote ask about the meetup saves a
note for the channel or conversation you are in. It is said when you join
that channel, and when you move to it, until /channelnote off takes it away.
/channelnote on its own says it. It follows a channel the server renames.

A note of your own about a person: /personnote bob met at the meetup saves
one. You hear "Your note for bob" the first time bob talks after the program
starts. Shift+F12, or /notethis, says the note for whoever sent the message
you are on, and /notethis and words saves a note about them, without typing
their name. /personnote bob says it, /personnote bob off takes it away, and
/personnote on its own says every note on the server you are on, and
/personnote here only the notes for the people in the channel you are in.
On the Speech tab, "Say my note about someone when they join a channel I am
in" (Alt+2), off at first, says it when they join, too; still once.

Two choices on the Speech tab of settings, both off at first. "Say how many
people are in a channel when I join it" (Alt+J there): joining says, for
example, "214 people in #python." "Say a channel's topic when I move to it"
(Alt+M there): going back to a channel you are in says its topic once, after
where you moved, or "No topic." Joining a channel says its topic anyway.

### What speaks, and braille

At first the program speaks through your screen reader if one is running,
and otherwise through a Windows voice. To choose, use "Speak with" on the
Speech tab of settings (Alt+H there): automatic, NVDA, JAWS, Narrator,
ZoomText, System Access, or a Windows voice (the newer ones, or the older
SAPI ones). With a Windows voice, choose the voice (Alt+V) and its speed from
0 to 100, where 50 is its own speed (Alt+D). "Try this voice" (Alt+E) says a
sentence the way you have chosen. If the one you chose cannot be used, for
example JAWS is not running, the program says so and speaks the automatic way.

Tick "Also show what is said on the braille display" (Alt+B there) and what
the program says also goes to your braille display, through the screen reader.
A Windows voice has no braille.

Words and names said another way: some nicknames and short words sound wrong,
or are long to listen to. On the Speech tab, "Words and names said another
way" (Alt+Y) has one to a line, such as  ty = thank you  or
xX_dragon_Xx = dragon. Nothing after the = means it is not said at all. Or type
/sayas ty = thank you, /sayas remove ty to take one away, and /sayas alone to
hear the list. Only what is spoken changes (and the braille display, which
shows what is said): the messages, logs and anything you copy keep the words as
they were written. A word is matched whole, in any case, so "ty" does not
change "type".

### Reminders, and sending later

/remind and a time, then words, reminds you then: /remind 10m check the oven
says "Reminder: check the oven" in 10 minutes, with the mention sound, and
puts it in Control+M's list. /later and a time, then a message, sends it then,
to the channel or conversation you are in now: /later 5m see you soon. If you
have left that channel or the server by then, it is not sent, and you are
told. A time is minutes, hours or seconds, such as 10m, 1h, 1h30m or 90s, or
just a number for minutes, at most a day. /reminders says what is waiting,
numbered; /reminders cancel 2 cancels the second, and /reminders cancel all
cancels them all.

/remind at 15:30 call mum reminds you at that time of day, today, or
tomorrow if it has passed; 3pm, 3:30pm and 9:05 work too. /later at 9:00
good morning sends a message at that time. /remind every 1h stretch reminds
you every hour until you cancel it with /reminders cancel; from every minute
to once a day. Only reminders repeat, not messages.

They are kept only while the program runs, unless you tick, on the Window
tab of settings, "Keep reminders, messages for later and /tell messages
saved when the program closes" (Alt+V there). Then a reminder that came due while the
program was closed is said when it starts. A message for later that came due
then is not sent late: you are told instead.

### Keeping half-typed text

At first, what is in the typing box stays there when you move to another
channel, so it would go to the new one. Tick "Keep half-typed text for each
channel" on the Window tab of settings (Alt+X there) to keep it with the
channel you left instead: the box is empty in the new place, or has what you
left there, and your words come back when you return. It is kept only while
the program runs.

### A message for when someone is back

Control+Shift+F8 puts "/tell " in the typing box. /tell bob see you at 8
waits until bob is next seen on the server you are on, then sends them "see
you at 8" privately, and you hear that it went. Someone is seen when they
join one of your channels, say something where you can see it, or change
their nickname to the one you gave. /tell on its own says what is waiting,
numbered; /tell cancel 2 cancels the second, and /tell cancel all all of
them. They are kept only while the program runs, unless you ticked "Keep
reminders, messages for later and /tell messages saved when the program
closes" on the Window tab (Alt+V there): then they wait again when it starts.

### Answering your last private message

Control+Shift+F9 puts "/answer " in the typing box. Type your words and
Enter: they go privately to whoever last sent you a private message, on any
server, and you stay where you are. /answer on its own says who that is.

### EMOJI

Control+Shift+7, or /emoji, opens the emoji list. Type in the search box to
narrow it, such as "smile" or "heart"; Down goes to the list. Each emoji is
read by its name, then its short code if it has one, then the emoji, such as
"smiling face with open mouth and smiling eyes, :smile:, 😄". Enter puts the
chosen one in the typing box, where the cursor is. The common ones come
first, after the emoji you used last: up to 10 of those are kept, newest
first, even after you close the program. The names come from the Unicode
list built into the program, so nothing is downloaded.

/emoji and a word, such as /emoji smile or /emoji tada, puts the best match
straight in the typing box, without the list.

"Turn :smile: and other emoji codes into emoji in messages I send" (Keys tab,
Alt+8), off at first: :smile:, :heart:, :+1:, :tada: and the like become the
emoji when you press Enter. So does any emoji's name with _ for spaces, such
as :grinning_face:. A code it does not know is sent as you typed it. With
it ticked, Tab finishes a code: type :thu and press Tab for ":thumbsup:",
said with its emoji, and Tab again for the next code that starts so.

"Say emoji by name, such as grinning face" (Speech tab, Alt+7), off at first:
the program's own speech says "nice party popper" for "nice 🎉". NVDA
already names emoji on its own; this is for when the program speaks some
other way, such as a Windows voice. The message list still shows the emoji.


### SAVED PHRASES

/phrase add Hello everyone, welcome! saves a phrase; /phrase add hi = Hello
everyone saves one with a name, hi. You can have 9. Alt+Shift+1 to Alt+Shift+9
put phrases 1 to 9 in the typing box, and you hear it: change it if you like,
then Enter sends it. /phrase 2 or /phrase hi does the same. /phrase on its own
says them, numbered, and /phrase remove 2 takes one away. They are kept in
your settings.

A phrase can have words that are filled in when it is put in the typing box:
{name} is whoever sent the message you are on, or else whoever last spoke in
the channel you are in; {channel} is the channel you are in; and {me} is your
nickname. /phrase add thanks = thanks {name}! puts "thanks bob!".


### Hearing another channel

Control+Shift+F12 puts "/peek " in the typing box. /peek #python says the
last 3 messages in #python, on the server you are on, without going there;
the # can be left out, and /peek python 5 says the last 5 (at most 10).
/peek and a nickname does the same for your conversation with them. Only
messages from people count, from when the program started.

### A voice of its own for one channel

Control+Shift+F7 puts "/channelvoice " in the typing box. /channelvoice list
says the Windows voices on your computer, numbered. /channelvoice 2 has the
second one speak the new messages in the channel or conversation you are in,
so you know where they are from; /channelvoice 2 70 makes it faster (0 to
100; 50 is the voice's own speed), and /channelvoice speed 70 changes only
the speed. /channelvoice on its own says which voice it has, and
/channelvoice off goes back to your usual speech. Everything else is still
spoken by your screen reader, and the two can speak at the same time. The
voice is kept for each server and channel, and follows a renamed channel.
Repeating messages with Control and a number uses your usual speech.

A person can have a voice of their own too. /personvoice list says the
Windows voices. /personvoice bob 2 has the second speak bob's new messages,
wherever bob talks; /personvoice bob 2 70 makes it faster, and /personvoice
bob speed 70 changes only the speed. A person's voice comes before a
channel's. /personvoice bob says bob's voice, /personvoice bob off goes back
to your usual speech, and /personvoice on its own says who has a voice.


### Bold and colours

Other people can make words bold, coloured or underlined. At first the
program leaves that out, as it always has. Tick "Say formatting in messages"
on the Speech tab of settings (Alt+F there) to hear it instead, such as
"this is [bold: important]" or "[red on yellow: warning]". Control+B and
Control+G put bold and colours in what you type, and other people see them.

### Taking your settings with you

On the Servers tab of settings, "Back up my settings..." (Alt+B), or
/backup, makes one zip file of your settings, sounds, scripts, spelling
words and saved messages. If you have chat logs, it asks whether to put them in too. Saved
passwords are left out, as they only work on your Windows account, and so are
each server's commands sent after connecting (they can hold a NickServ
password) and channel passwords, locked or not. Type them again after
restoring.

"Restore settings from a backup..." (Alt+R there), or /restore, asks which
backup, then asks before putting it back. Your settings, sounds, scripts,
spelling words and saved messages become the backup's, at once. A server that is in both keeps
the password saved now. /backup and /restore can be given a file; one
without a folder is in your Documents folder.

To run the program from a USB stick, unpack the zip there and put an empty
file called portable.txt beside SimpleIRC.exe. Everything is then kept in a
SimpleIRC-data folder beside it, instead of in your AppData folder. The
installer never does this. Saved passwords are locked to the Windows account
that saved them, so on another computer, type them again.

### Bouncers (znc and soju)

A bouncer stays connected for you, and plays back what you missed when you
come back. Tick "Bouncers" on the Window tab of settings (Alt+U there), then
connect again:

- The messages it plays back are shown as history, not spoken one by one,
  and then said as one line: "112 messages played back in #python". F9 and
  the review keys read them.
- ZNC's *status answers are said as server messages, not as a private
  conversation.
- On a soju bouncer, /bouncer lists its networks, and /bouncer add and a
  name adds one as a server of its own, connected through the same bouncer.
  The network is in that server's window, as "Bouncer network" (Alt+U).

### Files and direct chats (DCC)

Off until you switch it on, in settings on the DCC tab (Alt+A there), because
the other person learns your computer's address. It is never used on a server
you reach through a proxy such as Tor.

```
/dcc send name          offer someone a file; a window asks which (Control+Shift+F)
/dcc chat name          offer to talk directly, in a conversation called =name
Control+Shift+Y         take what you were offered (/dcc accept)
/dcc close              turn an offer down, or stop a transfer or chat
F12                     what is going on, and how far each file has got (/dcc)
/downloads              open the folder received files go in (Downloads\SimpleIRC)
```

Nothing is taken without you. Files that can run programs, such as .exe, are
named as such when offered, and so are archives such as .zip, which may have
programs inside; Windows warns before running one. If the downloads folder is
on a drive where Windows cannot mark files as from the internet, such as some
USB sticks, you are told. A file is never replaced: a second report.pdf is
saved as report (2).pdf.

An offer that points at a computer on your own home network is turned down,
unless the IRC server itself is on that network, as it may be a trick to
reach your router or printer. When you offer a file or a chat to someone
whose address the server shows, only a connection from that address, or from
a computer on your own home network, can take it. A flood of lines in a direct chat is shown, but only 2 a second are
spoken, and then you hear how many more came.

A file that stops part way is kept, as report.pdf.part, and /dcc says how far
it got. If the same person offers the same file again, you hear "bob offers
report.pdf again. You have 60 percent of it", and Control+Shift+Y carries on
from there. /dcc close on a stopped one deletes what you had. Parts older than
7 days are deleted when the program starts, and you are told. Files you send
can be carried on the same way.

Sending needs the other person to be able to connect to you, which a home
router may block. On the DCC tab, choose ports such as 5000-5010 (Alt+P) and
set your router to let people in on them. The tab also has the folder for
received files (Alt+F) and your internet address (Alt+I), for when the program
cannot work it out. Leave them blank and the program chooses.

### What you hear

```
Alt+S                   speech on or off
Alt+W                   speak your own messages too, or not
Control+Shift+B         in this channel: speak everything, only mentions, or nothing
```

In settings, on the Speech tab: quiet mode (only mentions, private messages
and important notices are spoken), saying when someone is typing to you,
other words that count as mentions, and saying web addresses as just their
site ("link to example.com").

### Sounds

There are sounds for messages, mentions, private messages, people joining and
leaving, connecting, and friends coming and going. Turn them on or off in
settings, on the Sounds tab.

A sound for one person: /personsound bob join plays the join sound when bob
says something in a channel, so you know who it is before the name. The
sounds to choose are mention, private, join, leave, connect, disconnect and
notify. A message that mentions you, and a private message, keep their own
sounds. /personsound bob off takes it away, and /personsound on its own says
who has one.

### Notifications and the system tray

On the Notifications tab of settings, each off until you switch it on:

```
Windows notification    while another program is in front, a mention or
                        private message shows a notification NVDA reads.
                        It says who and where, not what was said, unless
                        you tick "Show the message in notifications".
                        Choosing it brings this program forward, there.
                        At most one every 5 seconds; more become one.
Flash the taskbar       the program's taskbar button flashes for the same
System tray             closing the window keeps the program running, and
                        still talking. Windows+B goes to the tray: Enter on
                        its icon brings the window back, and its menu
                        (Applications key) has Show and Quit. /quit, or
                        Exit on the File menu, really closes.
Song changes            tells you when a new song or video starts playing
                        in Spotify, YouTube and others (see NOW PLAYING).
The time every hour     says the time on the hour, not in quiet hours.
```

A sound pack is a folder of WAV files inside the sounds folder (/soundsfolder
opens it), named message.wav, mention.wav, private.wav, join.wav, leave.wav,
connect.wav, disconnect.wav and notify.wav, and since 1.11 sent.wav (your own
message), notice.wav, invite.wav, kicked.wav (you are kicked) and dcc.wav (a
file or direct chat offered to you), and since 3.9 reply.wav (someone replies
to your message) and reaction.wav (someone reacts to it). A pack needs only
the files you want to change. The newer ones play what played before (a
notice the message sound, your own message nothing, a reply to you the
message sound, a reaction nothing) until a pack has them or you choose one,
on the Sounds tab or with /sound reply standard. Since version 3.75 there is also
action.wav, for someone doing an action with /me, such as "* bob waves". It
too plays only once you choose it: on the Sounds tab, or /sound me standard;
until then an action plays the message sound, as before. Since version 5.0
there is typing.wav, the click for someone starting to type. A pack
can also be a zip file put in the sounds folder; it is unpacked for you.

```
Alt+Shift+O             sounds off for 30 minutes, or back on (/soundsoff;
                        /soundsoff 10m for 10 minutes); they come back
                        by themselves
F6                      the next sound pack
F7                      the next sound for people joining (including off)
F8                      the next sound for people leaving (including off)
Control+F7, Control+F8  the pack quieter or louder (/soundvolume down, up)
Control+F6              the sounds in the channel you are in: every sound,
                        quieter, only mentions, or none (/channelsound)
```

### Links

Every web address people post is remembered, newest first.

```
Control+L               the list of links: Enter copies, or open it in your browser
Control+Shift+C         copy the newest link
Control+Shift+O         open the newest link
```

A link is only ever opened when you choose to, and only ordinary web pages.

### Several servers

Control+comma opens settings. The Servers tab lists your servers, with Add,
Add from the list of networks (Alt+W), Edit and Remove. Add from the list
fills in the network's address, a secure port, your nickname and its own
channel, for you to check and press OK. Each server has its address, port,
nickname, the channels to join, whether to connect at the start, and how to
sign in. It can also have:

- Second-choice nicknames (Alt+I), such as Apple_, Apple2: tried one after
  another if your nickname is in use when connecting.
- Channel passwords: write a channel that needs one as  #secret password  in
  the channels box. /join #secret password joins one now, and asks whether to
  remember it. Channel passwords are kept as written in your settings, not
  locked as your sign-in password is.
- Commands to send after connecting (Alt+O), one per line, such as
  /msg ChanServ invite #private. They are sent in order once you are signed
  in, before your channels are joined. Only commands for the server, such as
  /msg, /mode and /join, are sent; nothing a server or another person sends
  is ever run.
- If someone has your nickname, ask NickServ to give it back (Alt+R), off at
  first: with a password saved, it asks NickServ (REGAIN) for your nickname,
  and says so. It only asks once the server has signed you in, so your
  password never goes to someone pretending to be NickServ.
- Sign in without sending my password (Alt+H), off at first: see SIGNING IN
  TO YOUR ACCOUNT.
- Accept this server's own certificate (Alt+A), off at first. Some small
  servers make their own security certificate, which nobody vouches for, so
  the program refuses to connect. Ticked, it accepts that certificate the
  first time, remembers it, and says the start of its fingerprint. After
  that it refuses if the server ever shows a different one, as someone may be
  pretending to be the server. If the server's owner says they changed it,
  /forgetcertificate forgets the old one. /servercertificate says the whole
  fingerprint, to check with the server's owner. Certificates that an
  authority vouches for are checked as always.

```
Control+Page Down and Up  the next and previous server
/servers                  your servers and whether each is connected
/connect name             connect one; /disconnect name to stop
```

With more than one server, each message starts with its server's name.

If the connection drops, it reconnects by itself and joins your channels again.

### Signing in to your account

On networks such as Libera.Chat you can register your nickname, so nobody else
can use it. Type /register while connected (or File, Register your nickname):
a window explains it, then asks for your email address and a password, typed
twice. They are sent to NickServ for you, and the password is saved with the
server. NickServ's answer comes next; usually it sends a code to your email,
and says what to type.

Some servers can register you themselves, without NickServ. Tick "Register
nicknames the server's own way" on the Window tab (Alt+G there), and /register
uses that where the server offers it, and NickServ everywhere else. The
server's answer is said in plain words. If it sends you a code, type /verify
and the code to finish.

If you registered some other way, edit the server in
settings and fill in the password (and the login name, if it is not your
nickname). It signs in as it
connects. Windows locks the password before it is saved, and it is never
shown, spoken or written to a log. Signing in with a certificate instead is
also possible: see /fingerprint.

"Sign in without sending my password" (Alt+H in the server's window), off at
first, uses SCRAM where the server offers it: the program proves it knows your
password, and the server proves it knows it too, but the password itself is
never sent, not even to the server. It says "Signed in as ..., without sending
your password". If the server does not offer SCRAM, or it does not work for
your account, your password is sent the usual way, over the secure connection,
and the program says so. If the server cannot prove it knows your password,
the program stops signing in and sends nothing.

### Separate windows

Normally there is one message list for everything. In settings, on the Window
tab, "Separate windows" (Alt+B) gives each server, channel and conversation its
own window instead.

```
Alt+N                   the list of windows, with how many new messages each has
Control+Tab             the next window (Control+Shift+Tab the one before)
Alt+1 to 9              straight to a window
```

### Settings

Control+comma opens settings, in eleven tabs, each about one thing.
Control+Tab and Control+Shift+Tab move between them. Alt keys only reach the
tab you are on.
    Servers                 your servers
    Speech                  what is spoken: new messages, your own, quiet mode,
                            someone typing to you, short links, spell checking,
                            mention words, words said another way, people
                            signing in to and out of
                            their accounts, invites to other people, bots,
                            and which channel a private message is about
    Window                  what is shown: separate windows, the people list,
                            channel names, times, history when you join,
                            your messages echoed back, replies, reactions
                            and deleting messages, the server's warnings and
                            notes, following renamed channels, registering
                            the server's own way, /setname, and profiles
    Keys                    the review keys and the repeat keys
    Sounds                  sounds, the sound pack and its volume, and every
                            sound, each played as you move to it
    Notifications           for mentions and private messages while another
                            program is in front: a Windows notification, and
                            flashing the taskbar button; keeping the program
                            in the system tray when its window is closed;
                            hearing when the song playing changes; and the
                            time every hour
    Friends                 your friends list for each server, and whether you hear
                            friends come and go, and who is on when you connect
    Away                    marking you away after some minutes without using
                            the computer (0, never, at first), the away message,
                            and "While I am away, answer each private message
                            once with my away message" (Alt+R), off at first:
                            each person gets "I am away:" and your message, as a
                            notice, once until you are back; and "Tell my
                            channels when I go away or come back with /away"
                            (Alt+N), off at first, with the wordings they see,
                            and saying why and how long you were away (Alt+H)
    Scripts                 scripts, and asking before they send raw lines
    Privacy                 what others learn about you: which client you use,
                            when you are typing, where you have read up to,
                            whether chat logs are kept, and "Tell me when a new
                            version is out" (Alt+N), off at first. It asks the
                            program's GitHub page once a day, and never
                            downloads anything; it says where the new version
                            is, for you to open. /update asks now.
                            "Lock each server's commands sent after
                            connecting, and channel passwords" (Alt+O), off at
                            first: see PRIVACY
                            "Say the title of web pages people link to" (Alt+W),
                            off at first: when someone posts a link in a
                            channel or a private message, the program asks that
                            site for the page and says its title, such as
                            "Link: Python 3.15 released". The site learns your
                            computer's address, which is why it is off at first.
                            On a server reached through a proxy or Tor, titles
                            are never fetched, as that would show your real
                            address. Only public web sites are visited, never
                            your own computer or a device on your home network,
                            at most 2 at a time
    DCC                     file transfers and direct chats: on or off, the folder
                            for received files, ports, and your address

```
Switches marked IRCv3 only work on servers that offer them, and are off until
you choose them.

Changing a hotkey: /bind key /command, such as  /bind Ctrl+F2 /join #python
/unbind key removes one, and /keys reset puts them all back.

### Scripts

Simple IRC Client can run small mIRC-style scripts (.mrc files) from the
scripts folder (/scriptsfolder opens it). They are off until you switch them on
in settings. A script must ask you before sending anything straight to the
server. See example.txt in the scripts folder. /load only loads scripts from
the scripts folder, never from another folder or a network path. A script's
error is cleaned and cut short, and each script's errors are spoken at most
once every 10 seconds. A script can ask people things
with ctcp nick request, and hear the answers with on *:CTCPREPLY.

### Privacy

- Nothing is sent anywhere except to the IRC servers you set up.
- Chat logs are off until you switch them on.
- Telling people which client you use (CTCP replies) can be switched off.
- File transfers and direct chats (DCC) are off until you switch them on.
- Each server can go through a proxy, such as Tor: edit the server and fill in
  the proxy (tor, socks5://host:port or http://host:port).
- Server passwords are always locked by Windows before they are saved. With
  "Lock each server's commands sent after connecting, and channel passwords"
  (Privacy tab, Alt+O) ticked, those are locked the same way, as they can hold
  a password too, such as /msg NickServ identify. A backup always leaves them
  out, locked or not: type them again after restoring.

### Checking what you downloaded

Each release on GitHub has a checksums file, such as SimpleIRC-9.5-checksums.txt,
with a long code for the installer and the zip. If you got the program from
somewhere else, you can check it is the real one. In PowerShell, in the folder
with the file, type:
    Get-FileHash SimpleIRC-9.1-setup.exe
It says a Hash. If it is the same as the one in the checksums file, the file
is exactly the one released. If not, do not run it.

### Checking a server's certificate

/servercertificate says the whole fingerprint of the certificate the server
showed when you connected, and whether an authority vouches for it. With
"Accept this server's own certificate" ticked, check it with the server's
owner after the first connection: if it is not the same, type
/forgetcertificate, untick the setting, and do not connect again until you
know why.

### If something goes wrong

- No speech: check NVDA is running. The first message says whether speech is
  ready. The program works without speech; Alt+M reads the messages.
- Cannot connect: the message list says why. /reconnect tries again.
- Your files, in the SimpleIRC folder in AppData: settings.json (your
  settings), connection.log (what happened on the network, useful when
  something goes wrong), sounds, scripts and logs.
- If the settings file is ever damaged, the program says so, starts with the
  defaults, and keeps a copy as settings.broken.json.

### Licence

Simple IRC Client is free software under the MIT licence; see [LICENSE.txt](LICENSE.txt). The
software it is built with is listed in [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
