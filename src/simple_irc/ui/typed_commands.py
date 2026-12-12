"""What happens when you press Enter in the typing box, and the slash commands
that belong to the whole program. Commands that act on one server (join, part,
nick ...) are in connection_commands.py."""

from __future__ import annotations

import os
import re
import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import wx

from simple_irc.network import client_certificate, dcc
from simple_irc.network.connection_commands import CONNECTION_COMMANDS
from simple_irc.network.multiline import LINE_BREAK
from simple_irc.protocol.irc_protocol import irc_lower, split_text
from simple_irc.settings import say_as
from simple_irc.settings.key_bindings import key_table, parse_key, refused, spoken_key, with_binding
from simple_irc.settings.settings_store import (
    MAX_IGNORED,
    MAX_SPEAK_WORDS,
    MIN_SPEAK_WORDS,
    NOISE_MODES,
    SPEECH_MODES,
    clean_mention_words,
)
from simple_irc.ui import (
    actions_dialog,
    again_awayfor_lastprivate,
    answer,
    autofix_capital,
    back_place,
    battery_volume,
    busiest_whoami_nicks,
    channel_list_dialog,
    channel_notes,
    channel_settings_window,
    channel_voice,
    channel_words,
    clock_rejoin_ops,
    closeall_topwords_clear,
    countdown_moon_morse,
    emoji_support,
    fix_quote_active,
    key_help_news,
    lag_calc_dice,
    last_said,
    letters_comings,
    mentioned_away_uptime,
    message_length,
    now_playing,
    pc_flip_wifi,
    person_notes,
    person_sounds,
    person_voice,
    phrases,
    quiet_hours,
    quietest,
    random_soundsoff,
    read_all,
    register_dialog,
    seen_stats,
    send_wait,
    slap,
    snooze,
    snooze_from_copy,
    tell_support,
    time_tools,
    todo_list,
    topic_count_stopwatch,
    typed_kept,
    typing_speed_catchup,
    unit_convert,
    until_clock,
    waitfor_created_whosaid,
    where_pins,
    whois_window,
)
from simple_irc.ui.links_support import copy_to_clipboard
from simple_irc.ui.reminders import CLOCK_HELP, TIME_HELP, how_long, parse_clock, parse_time

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

NO_SERVER = "No server is set up. Press Control+comma to add one."
ADDRESSED = re.compile(r"([^\s:,]+)[:,]\s")  # "bob: hi" or "bob, hi" (release 4.47)
# Commands rarely the first word of a chat message, so "msg bob hi" counts as a forgotten
# slash; other commands only alone, or before a channel name (release 4.49).
LIKELY_COMMANDS = frozenset({"msg", "nick", "query", "whois", "notice"})
BIG_CHANNEL = 500  # more people than this, and you can choose to be asked before sending (4.71)


def since_clock(argument: str, now: datetime | None = None) -> int | None:
    """/ago at 14:00: seconds since that time today, or yesterday if it is still to come
    (release 4.70). None if it is not a time of day."""
    words = argument.split()
    clock = parse_clock(words[1]) if len(words) == 2 else None
    if clock is None:
        return None
    now = now or datetime.now()
    then = now.replace(hour=clock[0], minute=clock[1], second=0, microsecond=0)
    if then > now:
        then -= timedelta(days=1)
    return int((now - then).total_seconds())


HELP = (
    "Commands: /join channel, /part, /nick newname, /msg name message, "
    "/me action, /quit. Anything else you type is sent to the channel. "
    "Control K, or slash actions, finds anything the program can do by name, with its key, "
    "and does it. "
    "Every shortcut key does the same as a command you can type, so anything a key does can be typed. "
    "Control 1 to 9 repeat the latest messages. Control 0 repeats the last mention. "
    "Slash repeat number, or slash repeat mention, does the same. "
    "Control up and down step through everything printed. "
    "Alt Shift left and right step through messages from other people. "
    "Control comma, or slash settings, opens the settings window. "
    "Slash channel name switches where you type. Slash channels lists your channels. "
    "Slash reconnect connects again. Slash join channel key joins a channel with a key. "
    "Slash kick name reason removes someone, if you are an operator. "
    "Slash ban name bans them from the channel. "
    "In the typing box, Control B, or slash bold, starts or ends bold, and Control G, or slash colour, "
    "chooses a colour for what you type next; slash colour off ends it. "
    "Slash backup makes one zip file of your settings, sounds, scripts and spelling words, "
    "and slash restore puts one back, after asking; both are also on the Servers tab of settings. "
    "With Bouncers ticked in settings, a bouncer's played back messages are shown quietly as history, "
    "ZNC's star status answers as server messages, and slash bouncer lists the networks on a soju bouncer; "
    "slash bouncer add and a name adds one as a server of its own. "
    "Control R, or slash channelsettings, opens the channel's settings: its topic, its modes "
    "such as invite only and moderated, and its bans, each of which you can change if you are an operator. "
    "Slash servers lists your servers. Slash server name switches to one, "
    "and Control Page Up and Page Down go to the previous and next server, "
    "as do slash previousserver and slash nextserver. "
    "Slash connect and slash disconnect start and stop a server. "
    "To sign in to a server, put your login name and password in its settings, "
    "or a certificate file to sign in without a password. "
    "Slash fingerprint says your certificate's fingerprints, and copies one. "
    "Slash forgetcertificate forgets a server's own certificate, "
    "remembered when you accept it in its settings. "
    "Slash servercertificate says the fingerprint of the server's certificate, to check with its owner. "
    "Control L, or slash links, lists the links people have posted, and you can copy one or open it. "
    "Control Shift C copies the newest link. "
    "Slash copylink and slash openlink take a number, so slash copylink 2 is the second newest. "
    "Slash scripts lists your scripts. Slash load, slash unload and slash reload manage them. "
    "Slash scriptsfolder opens the scripts folder. "
    "Slash timers off stops every script timer. "
    "A script asks you before it first sends a line straight to the server. "
    "Slash scriptraw lists the scripts you allowed, and slash scriptraw forget name takes it back. "
    "Slash speakown, or Alt W, switches speaking your own messages on or off. "
    "Slash speech, or Alt S, switches speaking new messages on or off; slash speech on or off sets it. "
    "Slash ignore name hides everything that person sends you, slash unignore name lets them back, "
    "and slash ignore on its own lists who you ignore. "
    "Control N, or slash people, lists who is in the channel in a window. Slash names says it instead. "
    "Slash query name talks privately with someone, and slash close ends it. "
    "Control U, or slash unread, says which channels and conversations have new messages, "
    "and Control J, or slash jump, goes to the first and reads the latest of them. "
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
    "Control F, or slash find on its own, asks what to find in the messages. "
    "Slash find text searches straight away, going back from where you are. "
    "F3, or slash findnext, finds the next older match, and Shift F3, or slash findprevious, "
    "the next newer one. "
    "Control T, or slash when, says when the line you are on arrived. "
    "Showing the time on each line, and keeping chat logs, are in settings. "
    "Slash logs opens the chat logs folder. "
    "Control O, or slash readlog, lists your chat logs, newest first, to read in the program; "
    "Control F there searches every log. Slash readlog and a channel lists only that channel's. "
    "With spell checking on in settings, Control D, or slash spell, says the misspelt words you have "
    "typed, and Control D again offers spellings for one. Slash spell and some text checks that text. "
    "Slash update asks whether a new version is out, where this copy has an address to ask at. "
    "Slash join, a channel and its password, joins a channel that needs one, and offers to remember it. "
    "Control Enter, or slash addline, keeps the line you typed and lets you type the next; "
    "Enter sends them all, and Escape throws them away. "
    "Control E, or slash channelnoise, goes through showing all joins and leaves in the channel "
    "you are in, only those of people who talked recently, or none. "
    "Control M, or slash missed, lists every mention and private message, newest first; "
    "Enter goes there. "
    "Control I, or slash info and a name, shows who someone is in a window, with buttons to talk "
    "privately, ask their client, add them as a friend or ignore them. "
    "Slash register registers your nickname with NickServ, and saves the password "
    "so you are signed in by yourself. "
    "Separate windows for each server, channel and conversation can be switched on in settings. "
    "Then the Windows list, Alt N, shows them, with All messages first. "
    "Control Tab and Control Shift Tab, or slash window next and slash window previous, "
    "go to the next and previous window, and Alt 1 to 9, or slash window and a number, go to one. "
    "Slash windows lists them, slash window name goes to one, and slash close closes the one you are in. "
    "A list of the people in the channel you are in can be shown beside the messages, also in settings. "
    "Alt P goes to it. Enter puts a name in the typing box, Control Q talks privately with them, "
    "and Control P starts a private message to them. The Applications key gives a menu "
    "with those, and to ask who they are, change their rank or kick them. "
    "Most commands have a shortcut key too. Slash keys lists them all, "
    "slash keys and a key says what one does, "
    "slash bind key command gives a key a command, slash unbind key removes one, "
    "and slash keys reset puts them back. "
    "Keys for commands that need a name or text put the command in the typing box for you to finish, "
    "such as Control Shift J for slash join. F1 is slash help. "
    "Slash speak next, or Control Shift B, goes on to the next of all, mentions and off. "
    "Slash speak toggle, or Control Shift 9, turns speech in this channel off, or back on. "
    "Sounds and quiet mode are in settings. "
    "Slash soundpack lists the sound packs and chooses one, and F6 goes to the next pack. "
    "A pack is a folder of WAV files in the sounds folder, which slash soundsfolder opens. "
    "F7, or slash sound join next, changes the sound for people joining, "
    "and F8, or slash sound leave next, the sound for people leaving or quitting. "
    "Slash sound on its own says every sound, and slash sound join off silences one. "
    "Control F7 and Control F8, or slash soundvolume down and up, make the pack quieter or louder. "
    "Control F6, or slash channelsound next, changes the sounds in the channel you are in: "
    "every sound, quieter, only mentions, or none. A sound pack can also be a zip file in the sounds "
    "folder, and it is unpacked for you. "
    "On servers with IRCv3, slash caps says which abilities are switched on. "
    "F9, or slash history, asks the server for the latest messages where you are talking, "
    "and slash history and a number asks for that many. "
    "In settings you can choose to fetch history when you join, to hear when someone is typing to you, "
    "to let people see when you type, to show your messages as the server sends them back, "
    "and to share where you have read up to with your other devices. "
    "Slash version name asks which client someone uses, or Control Shift V. "
    "Slash ping name says how long their answer takes, or Control Shift H. "
    "Slash time name asks their time. "
    "In a private conversation, these ask the person you are talking to if you leave out the name. "
    "Slash ctcp name request asks anything else, such as slash ctcp bob clientinfo. "
    "Their answers are spoken. "
    "File transfers and direct chats (DCC) can be switched on in settings, on the DCC tab. "
    "Then slash dcc send name, or Control Shift F, offers someone a file, and asks which. "
    "Slash dcc chat name offers to talk directly, in a conversation called equals and their name. "
    "When someone offers you something, Control Shift Y, or slash dcc accept, takes it, "
    "and slash dcc close turns it down or stops it. "
    "A file that stops part way is kept, and if the same person offers it again, slash dcc accept "
    "carries on from where it stopped. Slash dcc close on a stopped one deletes what you had. "
    "F12, or slash dcc, lists what is going on, with a number to choose each by. "
    "Slash downloads opens the folder received files go in. "
    "F11, or slash list, opens the server's channel list. Type in the search box to narrow it "
    "by name and topic, then Down to the list, and Enter joins a channel. "
    "Slash list and words opens it already searched. "
    "Slash notify add name puts someone on your friends list for the server you are on: "
    "you hear when they come online and go offline. Slash notify remove name takes them off. "
    "F4, or slash notify, says who on your list is online, and slash notify list says everyone on it. "
    "With replies ticked in settings, F2, or slash reply, replies to the message you are on in the "
    "message list, or the newest one where you are typing: type your reply and press Enter. "
    "Slash reply and text replies at once, and slash reply off stops replying. "
    "With reactions ticked, Shift F2, or slash react, offers reactions to choose from, "
    "and slash react and a reaction sends it; slash react fire sends the emoji called fire, "
    "and the list ends with other emoji. "
    "With deleting ticked, Control Shift Delete, or slash deletemessage, deletes your message, "
    "after asking. The Applications key in the message list gives a menu of these. "
    "Control F2, or slash thread, shows the conversation a message belongs to: it and every reply, "
    "oldest first, and Enter there replies to the one you are on. "
    "Reacting again with the same reaction takes it back, as does slash unreact. "
    "With replies and reactions counting as mentions, ticked on the Speech tab, they are spoken in "
    "quiet mode and listed by Control M. The reply and reaction sounds can be chosen on the Sounds tab. "
    "Control F11, or slash savemessage, saves the message you are on in the message list, or the newest, "
    "to keep. Shift F11, or slash saved, lists your saved messages, to copy or remove. "
    "With Show people's profiles ticked, Control F12, or slash profile and a name, says their profile, "
    "such as pronouns and status. Slash myprofile says yours, and slash myprofile pronouns and words "
    "sets one: status, name and homepage too. "
    "Slash sayas word equals how to say it changes how a word or name is spoken, "
    "such as slash sayas ty = thank you; slash sayas remove word takes it away, "
    "and the Speech tab has the whole list. "
    "Slash autofix teh = the fixes teh in every message you send; slash autofix remove teh "
    "takes it away, and slash autofix on its own lists them. "
    "Slash remind and a time, such as 10m, then words, reminds you then. "
    "Slash remind at 15:30 and words reminds you at that time of day, "
    "and slash remind every 1h and words, every hour. "
    "Slash later and a time, or at and a time of day, then a message, sends it then, where you are now. "
    "Slash reminders says what is waiting, and slash reminders cancel and a number cancels one. "
    "Control Shift F6, or slash channelwords and words, adds words that count as mentions "
    "only in the channel you are in. Slash channelwords says them, "
    "slash channelwords remove and a word takes one away, and slash channelwords off all of them. "
    "Control Shift F8, or slash tell and a nickname, then a message, "
    "sends it to them when they are next seen. "
    "Slash tell lists them, and slash tell cancel and a number cancels one. "
    "Control Shift F7, or slash channelvoice, gives the channel you are in a Windows voice of its own: "
    "slash channelvoice list says the voices, and slash channelvoice off goes back. "
    "Slash exportsaved writes your saved messages to a text file. "
    "Control Shift F9, or slash answer and words, sends them to whoever last sent you a private message. "
    "Control Shift F12, or slash peek and a channel, says its last 3 messages while you stay where you are. "
    "Slash phrase add and words saves a phrase, and Alt Shift and a number, or slash phrase and its number, "
    "puts it in the typing box. Slash quiethours and two times, such as 22:00 7:00, "
    "makes it quiet between them every day. "
    "Slash hush and a name: their messages are shown but not spoken. Slash unhush undoes it. "
    "Add a time, such as slash hush bob 30m, to hush them only for a while. "
    "Slash speakwords 40 says at most 40 words of a long new message, and slash speakwords off all of it. "
    "Slash personsound and a name, then a sound such as join, plays that sound when they speak. "
    "Slash last and a name says what they last said, and slash seen and a name when they were last around. "
    "Slash stats says how busy the channel you are in has been. "
    "Slash snooze 30m speaks only mentions in the channel you are in for 30 minutes. "
    "Alt Shift L, or slash length, says how long the message you are typing is. "
    "Slash fix teh the corrects a word in what you just sent, sending star the. "
    "Slash active says who has spoken in this channel in the last 10 minutes. "
    "Alt Shift Q, or slash cite, puts the message you are on in the typing box, in quotes. "
    "Alt Shift W, or slash where, says where you are. Slash oldtopic says the topic before it changed. "
    "Slash pin makes this channel a favourite, slash unpin stops, slash pinned lists them, "
    "and Alt Shift P goes to the next favourite. "
    "Slash lag says how long the server takes to answer. Slash calc and a sum says the answer. "
    "Slash roll 2d6 rolls dice, and slash pick and choices picks one; add send to send it. "
    "Slash typing says who is typing here. Alt Shift F and Alt Shift S, or slash faster and slash slower, "
    "change the speed of the program's own voice. Slash catchup says what was said here while you were away. "
    "Slash snoozeall 30m snoozes every channel. Slash from and a name says their last messages here. "
    "Alt Shift C, or slash copylast, copies the newest message here; slash copylast 3 the last three. "
    "Slash letters and a name spells it. Slash ignore bob 1h ignores bob for an hour. "
    "Slash joined says who joined or left this channel in the last 10 minutes. "
    "Slash busiest says which channels are busiest. Slash whoami says your nickname, server and channels. "
    "Slash nicks and a name says the nicknames they have used. "
    "Alt Shift M, or slash mentioned, starts an answer to whoever last mentioned you here. "
    "Slash awaylist says who here is away. Slash uptime says how long the program and servers have run. "
    "Alt Shift R, or slash readall, marks every channel read. "
    "Alt Shift B, or slash back, goes back to where you were before. "
    "Slash topicwho says who set the topic. Slash count and a word says how often it came up here. "
    "Slash stopwatch starts timing, says how long, and slash stopwatch stop stops it. "
    "Alt Shift T, or slash clock, says the time and date. Slash rejoin leaves and joins the channel again. "
    "Slash ops says who the channel's operators are. "
    "Slash random picks someone in the channel by chance. "
    "Slash closeall closes every private conversation. Slash topwords says the words used most here. "
    "Slash clear empties the message list here; chat logs are kept. "
    "Slash waitfor and a nickname tells you when they next speak. "
    "Slash created says when the channel was made. "
    "Slash whosaid and a word says who last said it here. "
    "Alt Shift A, or slash sayagain, says the last thing said again. "
    "Slash awayfor 30m lunch marks you away, and back by yourself after 30 minutes. "
    "Slash lastprivate says your last private message. "
    "Slash quietest says which of your channels have been quiet longest. "
    "Slash nowplaying, or slash np, says in this channel what is playing in Spotify, YouTube and others; "
    "Alt Shift N, or slash nowplaying me, just tells you. "
    "Slash nowplaying words and your own words changes what slash nowplaying says. "
    "Alt Shift K, or slash media pause, plays or pauses your player; "
    "Alt Shift Page Down, or slash media next, skips; Alt Shift Page Up, or slash media back, goes back. "
    "Slash media shuffle and slash media repeat change those. Slash songs says the last songs heard. "
    "Slash until 17:00 says how long until then. "
    "Slash media where says how far through the song; "
    "slash media forward 30s and slash media rewind 30s jump. "
    "Slash todo and words adds to your to-do list; slash todo reads it; slash todo done 2 crosses one off. "
    "Alt Shift D reads your to-do list. Alt Shift I, or slash media where, says how far through the song. "
    "Slash media sleep 30m pauses your player after 30 minutes. "
    "Slash convert 5 km to miles converts units. "
    "Slash battery says the battery level. Slash volume says the computer's volume; "
    "slash volume 40, up, down or mute changes it. "
    "Slash slap and a name slaps them with a large trout; slash slap words changes what it says. "
    "Slash pc says how long the computer has been on, its memory and free space. "
    "Slash flip tosses a coin; slash flip send sends it. Slash wifi says your Wi-Fi network and signal. "
    "Slash days 25 dec says how many days until then. "
    "Slash pomodoro start times 25 minutes of work, then 5 of break; slash pomodoro stop ends it. "
    "Slash breathe guides your breathing for a minute; slash breathe stop ends it. "
    "Slash countdown 10 counts down out loud. Slash moon says the moon's phase. "
    "Slash morse hello plays it as Morse code beeps. "
    "Alt Shift Up and Down, or slash follow and slash follow next, step through one person's messages. "
    "Slash topics lists the channel's topics since you joined. "
    "Alt Shift Home and End, or slash oldest and slash newest, jump to the oldest or newest message. "
    "Control Shift Page Up and Page Down, or slash mentionback and slash mentionnext, "
    "step through the messages that name you. "
    "Alt Shift F1 and F2, or slash linkback and slash linknext, step through messages with links. "
    "Control Shift F1 and F2, or slash friendback and slash friendnext, step through friends' messages. "
    "Control Shift F3, or slash sincemine, goes to the first message since you last spoke here. "
    "Control Shift F4 and F5, or slash opback and slash opnext, step through operators' messages. "
    "Shift F5 and F6, or slash tenback and slash tennext, move 10 messages back or on. "
    "Shift F7 and F8, or slash firstback and slash firstnext, step through each person's first message. "
    "Alt F1 and F2, or slash mineback and slash minenext, step through your own messages. "
    "Alt F5 and F6, or slash actionback and slash actionnext, step through actions. "
    "Alt F7 and F8, or slash longback and slash longnext, step through long messages. "
    "Alt F11 and F12, or slash gapback and slash gapnext, step through messages after 10 minutes of quiet. "
    "Control F1 and F3, or slash toback and slash tonext, step through messages to whoever sent "
    "the one you are on. "
    "The reading keys can say a long quiet before a message. "
    "Alt F9, or slash jointhis, joins the channel named in the message you are on. "
    "Control F9, or slash usethis, puts its words in the typing box. "
    "Control Backspace can delete the word before the cursor. "
    "Shift F9, or slash namethis, puts the name of whoever sent it where you are typing. "
    "Shift F4, or slash answered, goes to the message it answers. "
    "Alt F3 and Alt Shift F3, or slash askedback and slash askednext, step through questions to you. "
    "Control F5, or slash unanswered, says the questions to you not answered yet. "
    "Shift F1, or slash talkers, says who spoke since the message you are on. "
    "Enter in an empty typing box can read the next message. "
    "On the Away tab, your channels can be told when you go away and come back. "
    "The reading keys can skip messages slash hidewords hides. "
    "Slash personnote bob and words keeps a note about bob, said the first time bob talks; "
    "Shift F12, or slash notethis, says the note for whoever sent the message you are on; "
    "slash notethis and words saves one. "
    "Slash lastgo bob goes to where bob last spoke, with your reading place on it. "
    "Control Shift 1 and 2, or slash betweenback and slash betweennext, follow two people's conversation. "
    "Control Shift 3, or slash linkthis, puts the link in the message you are on in the typing box. "
    "Slash myquestion says whether anyone answered the last question you asked here. "
    "Slash speak friends speaks only your friends, and mentions, where you are. "
    "Control Shift 4, or slash namelast, puts the name of whoever last spoke here in the typing box. "
    "Control Shift 5, or slash shareclient, puts a message about this program and where to get it "
    "in the typing box. "
    "Control Shift 6, or slash keyhelp, makes each key say what it does instead of doing it; "
    "Escape stops. Slash whatsnew says what is new in this version. "
    "With Wait before sending ticked on the Keys tab, Escape, or slash takeback, "
    "puts a message that is still waiting back in the typing box. "
    "Slash sendwait 5 makes messages wait 5 seconds, from 1 to 10. "
    "Control Shift 7, or slash emoji, opens a list of emoji to search; slash emoji and a word, "
    "such as slash emoji smile, puts the best match in the typing box. "
    "A saved phrase can have curly name, curly channel and curly me in it, filled in when it is used. "
    "Slash personvoice bob 2 has the second Windows voice speak bob's messages. "
    "Control Shift F11, or slash answeredby, goes to the next message answering the one you are on. "
    "On the Keys tab, new messages can stay quiet while you read back, "
    "and Control J can go to the first unread message instead of reading them all. "
    "The reading keys can say where each message is, such as 12 of 40, "
    "and Shift Enter can send what you typed as an action, as slash me does. "
    "The reading keys can skip people you hushed, "
    "and you can be asked before sending in a channel of more than 500 people, "
    "or before sending the same message twice in a row. "
    "Alt Shift F5 and F6, or slash questionback and slash questionnext, step through questions. "
    "Alt Shift F7 and F8, or slash speakerback and slash speakernext, go back or on to where "
    "someone else starts talking. "
    "Slash amsg and a message sends it to every channel you are in on this server. "
    "Alt Shift H, or slash position, says where you are reading. "
    "Alt Shift X, or slash mark, marks the message you are on; "
    "Alt Shift J, or slash gomark, goes back to it. "
    "Alt Shift Y, or slash answerthis, answers whoever sent the message you are on. "
    "Alt Shift E, or slash copythis, copies it. "
    "Alt Shift U, or slash openthis, opens its link. "
    "Alt Shift V, or slash aboutthis, tells you about whoever sent it. "
    "Alt Shift F9, or slash privatethis, talks privately with them. "
    "Slash forwardthis and a name, or Alt Shift F11, sends it on to someone privately. "
    "On the Keys tab, the reading keys can skip very short messages, such as ok. "
    "Alt Shift G, or slash readon, reads every message from there to the newest. "
    "Slash ago 10m goes to the first message from 10 minutes ago, "
    "and slash ago at 14:00 to the first from then. "
    "Alt Shift Z, or slash return, goes back to where you were before a jump. "
    "Alt Shift Enter, or slash gothere, goes to the channel the message you are on came from. "
    "On the Keys tab you can have the message list follow the reading keys, hear how many messages "
    "came while you read back, and keep a reading place for each channel. "
    "It also has choices for the typing box: Tab finishes channel names, Escape empties it, "
    "and a warning when you address someone who is not in the channel. "
    "It can also suggest the closest command when you mistype one, such as join for jion, "
    "and ask before sending a message that looks like a command without its slash. "
    "It can put a message a channel refuses back in the typing box, "
    "and ask before sending a message that goes in several parts. "
    "The reading keys can skip bots, and say how long ago each message came. "
    "Alt Shift O, or slash soundsoff, turns sounds off for 30 minutes, or as long as you say, such as 10m. "
    "Slash hidewords and words separated by commas hides channel messages with them; "
    "slash hidewords off stops. "
    "Slash channelnote and words saves a note for the channel you are in, said when you go there. "
    "With Let me change my real name ticked, slash setname and words changes your real name. "
    "With Register nicknames the server's own way ticked, slash register asks the server itself, "
    "and slash verify and the code finishes. "
    "Slash help says all this again, and Control K finds any action by name."
)


# The commands for the whole program that TypedCommands.handle knows by name.
# Server commands are in CONNECTION_COMMANDS. test_window.py checks the two agree.
COMMANDS = (
    "settings",
    "quit",
    "help",
    "speakown",
    "ignore",
    "unignore",
    "unread",
    "speak",
    "find",
    "logs",
    "windows",
    "window",
    "keys",
    "bind",
    "unbind",
    "fingerprint",
    "repeat",
    "nextserver",
    "previousserver",
    "people",
    "jump",
    "findnext",
    "findprevious",
    "when",
    "speech",
    "scriptsfolder",
    "servers",
    "server",
    "connect",
    "disconnect",
    "links",
    "copylink",
    "openlink",
    "load",
    "unload",
    "reload",
    "scripts",
    "timers",
    "scriptraw",
    "sound",
    "soundpack",
    "soundsfolder",
    "soundvolume",
    "channelsound",
    "downloads",
    "list",
    "notify",
    "readlog",
    "spell",
    "update",
    "actions",
    "register",
    "info",
    "missed",
    "channelsettings",
    "bouncer",
    "backup",
    "bold",
    "colour",
    "restore",
    "channelnoise",
    "addline",
    "reply",
    "react",
    "deletemessage",
    "thread",
    "unreact",
    "savemessage",
    "saved",
    "profile",  # release 3.18
    "sayas",  # release 3.22
    "remind",  # release 3.23
    "later",
    "reminders",
    "channelwords",  # release 3.24
    "tell",  # release 3.28
    "channelvoice",  # release 3.29
    "exportsaved",  # release 3.30
    "answer",  # release 3.31
    "peek",  # release 3.32
    "phrase",  # release 3.35
    "quiethours",  # release 3.36
    "hush",  # release 3.37
    "unhush",
    "speakwords",  # release 3.40
    "personsound",  # release 3.41
    "last",  # release 3.43
    "lastgo",  # release 5.3
    "betweenback",  # release 5.5
    "betweennext",
    "linkthis",  # release 5.7
    "myquestion",  # release 6.3
    "hidewords",  # release 3.44
    "channelnote",  # release 3.45
    "personnote",  # release 4.93
    "notethis",
    "personvoice",  # release 4.94
    "answeredby",  # release 4.95
    "seen",  # release 3.46
    "stats",  # release 3.47
    "snooze",  # release 3.48
    "length",  # release 3.50
    "fix",  # release 3.51
    "active",  # release 3.52
    "cite",  # release 3.53
    "where",  # release 3.54
    "oldtopic",  # release 3.55
    "pin",  # release 3.56
    "unpin",
    "pinned",
    "lag",  # release 3.57
    "calc",  # release 3.58
    "roll",  # release 3.59
    "pick",
    "typing",  # release 3.60
    "faster",  # release 3.61
    "slower",
    "catchup",  # release 3.62
    "snoozeall",  # release 3.63
    "from",  # release 3.64
    "copylast",  # release 3.65
    "letters",  # release 3.66
    "joined",  # release 3.68
    "busiest",  # release 3.69
    "whoami",  # release 3.70
    "nicks",  # release 3.71
    "mentioned",  # release 3.72
    "namelast",  # release 6.5
    "shareclient",  # release 6.7
    "keyhelp",  # release 6.9
    "whatsnew",  # release 7.0
    "takeback",  # release 8.0
    "autofix",  # release 8.1
    "sendwait",  # release 8.6
    "emoji",  # release 7.1
    "awaylist",  # release 3.73
    "uptime",  # release 3.74
    "readall",  # release 3.78
    "back",  # release 3.79
    "topicwho",  # release 3.81
    "count",  # release 3.82
    "stopwatch",  # release 3.83
    "clock",  # release 3.84
    "rejoin",  # release 3.85
    "ops",  # release 3.86
    "random",  # release 3.87
    "soundsoff",  # release 3.88
    "closeall",  # release 3.89
    "topwords",  # release 3.90
    "clear",  # release 3.91
    "waitfor",  # release 3.92
    "created",  # release 3.93
    "whosaid",  # release 3.94
    "sayagain",  # release 3.95
    "awayfor",  # release 3.96
    "lastprivate",  # release 3.97
    "quietest",  # release 3.98
    "nowplaying",  # release 3.99
    "np",
    "media",  # release 4.2
    "songs",  # release 4.3
    "until",  # release 4.5
    "todo",  # release 4.8
    "convert",  # release 4.11
    "battery",  # release 4.12
    "volume",  # release 4.13
    "slap",  # release 4.14
    "pc",  # release 4.15
    "flip",  # release 4.16
    "wifi",  # release 4.17
    "days",  # release 4.19
    "pomodoro",  # release 4.20
    "breathe",  # release 4.21
    "countdown",  # release 4.22
    "moon",  # release 4.23
    "morse",  # release 4.24
    "follow",  # release 4.25
    "topics",  # release 4.27
    "oldest",  # release 4.28
    "newest",
    "mentionback",  # release 4.29
    "mentionnext",
    "tenback",  # release 4.72
    "tennext",
    "firstback",  # release 4.73
    "firstnext",
    "mineback",  # release 4.75
    "minenext",
    "actionback",  # release 4.76
    "actionnext",
    "longback",  # release 4.77
    "longnext",
    "gapback",  # release 4.78
    "gapnext",
    "toback",  # release 4.79
    "tonext",
    "jointhis",  # release 4.82
    "usethis",  # release 4.83
    "namethis",  # release 4.84
    "answered",  # release 4.85
    "askedback",  # release 4.86
    "askednext",
    "unanswered",  # release 4.87
    "talkers",  # release 4.88
    "opback",  # release 4.65
    "opnext",
    "friendback",  # release 4.62
    "friendnext",
    "sincemine",  # release 4.63
    "linkback",  # release 4.58
    "linknext",
    "questionback",  # release 4.53
    "questionnext",
    "speakerback",  # release 4.54
    "speakernext",
    "position",  # release 4.30
    "mark",  # release 4.31
    "gomark",
    "answerthis",  # release 4.32
    "copythis",  # release 4.33
    "openthis",  # release 4.35
    "aboutthis",  # release 4.36
    "privatethis",  # release 4.55
    "forwardthis",  # release 4.57
    "readon",  # release 4.37
    "ago",  # release 4.38
    "return",  # release 4.39
    "gothere",  # release 4.40
)


class TypedCommands:
    """Handling what you type."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.slash_warned = ""  # the text you were just asked about (release 4.49)
        self.speech_before: dict[tuple[str, str], str] = {}  # what /speak toggle turns back on (9.2)
        self.split_warned = ""  # the long message you were just asked about (release 4.60)
        self.big_warned = ""  # the message for a big channel you were just asked about (release 4.71)
        self.repeat_warned = ""  # the repeated message you were just asked about (release 4.74)
        self.waiting = send_wait.SendWait(self)  # a message that can be taken back (release 8.0)

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def on_enter(self, event: wx.CommandEvent) -> None:
        frame = self.frame
        text = frame.input_box.GetValue().strip()
        kept = frame.several.take()  # lines kept with Control+Enter (release 2.7)
        if kept:
            frame.input_box.Clear()
            lines = [*kept, text] if text else kept
            for line in lines:
                typed_kept.add_to_history(frame, line)  # checked for NickServ too (release 9.3)
            self.send_lines(lines)
            return
        if not text:
            if frame.settings.enter_reads:
                frame.review.step("chat", 1)  # release 4.89
            return
        if self.slash_forgotten(text):
            return  # kept in the typing box: Enter again sends it (release 4.49)
        if self.split_asked(text):
            return  # kept in the typing box: Enter again sends it (release 4.60)
        if self.big_asked(text):
            return  # kept in the typing box: Enter again sends it (release 4.71)
        if self.repeat_asked(text):
            return  # kept in the typing box: Enter again sends it (release 4.74)
        conn = frame.servers.active
        if conn is not None and conn.channel:
            conn.send_typing(conn.channel, "sent")  # the message says you stopped typing
        frame.input_box.Clear()
        typed_kept.add_to_history(frame, text)  # not kept if typed to NickServ (release 9.1)
        if text.startswith("/"):
            self.handle(text)
            return
        if frame.settings.wait_to_send:  # release 8.0
            self.waiting.wait(text)
            return
        self.send_text(text)

    def send_lines(self, lines: list[str]) -> None:
        """Send several lines as messages, one after another: pasted, or kept with
        Control+Enter. None is run as a command, even one starting with /."""
        frame = self.frame
        conn = frame.servers.active
        if conn is None:
            self.say(NO_SERVER)
            return
        if not conn.channel or (not conn.connected and not conn.channel.startswith("=")):
            self.say("Those lines were not sent: you are not connected and in a channel or conversation.")
            return
        if len(lines) > 1 and conn.multiline.usable() and not conn.channel.startswith("="):
            self.send_text("\n".join(lines))  # as one message (release 3.4, multiline.py)
            return
        for line in lines:
            self.send_text(line)

    def send_text(self, text: str) -> None:
        """Send what you typed to the channel or conversation you are in, as a message."""
        frame = self.frame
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
        text = autofix_capital.fixed(frame.settings, text)  # releases 8.1 and 8.2
        if frame.settings.emoji_codes:  # release 7.3
            text = emoji_support.from_codes(text)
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
        if not conn.connected and not (conn.channel or "").startswith("="):  # a direct chat needs no server
            conn.add_message("Not connected, so that was not sent.", speak=True)
        elif conn.channel:
            reply = frame.message_choice.take_reply(conn)  # release 3.5
            if reply is not None:
                parts = conn.message_actions.send_reply(reply, text)
                note = ", replying to you" if reply.own else f", replying to {reply.nick}"
            else:
                parts = conn.send_chat(conn.channel, text)
                note = ""
            if not parts:
                return  # a direct chat that has ended, which it said
            conn.last_sent[irc_lower(conn.channel)] = text  # for /fix (release 3.51)
            text = text.replace("\n", LINE_BREAK)  # pasted lines sent as one (release 3.4)
            logged = f"{conn.nick}{note}: {text}"
            if private:
                who = conn.channel[1:] + ", directly" if conn.channel.startswith("=") else conn.channel
                conn.show_own("You to " + who + note + ": " + text, conn.channel, logged)
            else:
                conn.show_own(conn.channel_label(conn.channel, f"You{note}: {text}"), conn.channel, logged)
                self.warn_not_here(conn, text)
            if parts > 1 and frame.settings.say_parts:
                frame.review.speak_now(f"Sent in {parts} parts.")
            if frame.settings.back_on_talk and conn.away_by_hand and not private:
                conn.handle_command("away", "")  # marked back when you talk (release 4.61)
            frame.review.spoke(conn, conn.channel, text)  # for /sincemine (4.63) and /myquestion (6.3)
        else:
            conn.add_message("You are not in a channel. Type /join and a channel name.", speak=True)

    def slash_forgotten(self, text: str) -> bool:
        """ "join #python" without its slash, if you chose to be asked (release 4.49): say so
        and keep it in the typing box. Enter again on the same text sends it as a message."""
        warned, self.slash_warned = self.slash_warned, ""
        if not self.frame.settings.forgot_slash or text.startswith("/") or text == warned:
            return False
        from simple_irc.ui.typing_helpers import command_names

        words = text.split()
        first = words[0].lower()
        if first not in command_names():
            return False
        looks = len(words) == 1 or words[1][:1] in ("#", "&") or first in LIKELY_COMMANDS
        if not looks:
            return False
        self.slash_warned = text
        self.say(f"That looks like the /{first} command. Press Enter again to send it as a message.")
        return True

    def repeat_asked(self, text: str) -> bool:
        """The same message you just sent in the same place, if you chose to be asked
        (release 4.74): say so, and keep it in the typing box. Enter again sends it."""
        warned, self.repeat_warned = self.repeat_warned, ""
        conn = self.frame.servers.active
        if not self.frame.settings.ask_repeat or text == warned or conn is None or not conn.channel:
            return False
        if text.startswith("/") or conn.last_sent.get(irc_lower(conn.channel)) != text:
            return False
        self.repeat_warned = text
        self.say("You just sent that. Press Enter again to send it again.")
        return True

    def big_asked(self, text: str) -> bool:
        """A message for a channel of more than BIG_CHANNEL people, if you chose to be asked
        (release 4.71): say how many, and keep it in the typing box. Enter again sends it."""
        warned, self.big_warned = self.big_warned, ""
        conn = self.frame.servers.active
        if not self.frame.settings.ask_big or text == warned or conn is None or not conn.channel:
            return False
        if conn.channel[:1] not in ("#", "&") or (
            text.startswith("/") and not text.lower().startswith("/me ")
        ):
            return False
        people = len(conn.members.nicks(conn.channel))
        if people <= BIG_CHANNEL:
            return False
        self.big_warned = text
        self.say(f"{conn.channel} has {people} people. Press Enter again to send it.")
        return True

    def split_asked(self, text: str) -> bool:
        """A message too long for one line, if you chose to be asked (release 4.60): say how
        many parts, and keep it in the typing box. Enter again on the same text sends it."""
        warned, self.split_warned = self.split_warned, ""
        conn = self.frame.servers.active
        if not self.frame.settings.ask_split or text == warned or conn is None or not conn.channel:
            return False
        action = text.lower().startswith("/me ")
        if text.startswith("/") and not action:
            return False
        if conn.multiline.usable() and not conn.channel.startswith("="):
            return False  # the server takes it as one message
        body = text[4:] if action else text
        parts = len(split_text(body, conn.room_for(conn.channel, action)))
        if parts < 2:
            return False
        self.split_warned = text
        self.say(f"That will be sent in {parts} parts. Press Enter again to send it.")
        return True

    def did_you_mean(self, command: str) -> str:
        """ "Unknown command /jion. Did you mean /join?", if you chose that (release 4.48); else ""."""
        if not self.frame.settings.suggest_commands:
            return ""
        from simple_irc.ui.typing_helpers import closest_commands

        near = closest_commands(command)
        if not near:
            return ""
        return f"Unknown command /{command}. Did you mean " + " or ".join("/" + name for name in near) + "?"

    def warn_not_here(self, conn: ServerConnection, text: str) -> None:
        """After "bob: hi" in a channel, say "bob is not in #test." if you chose that and bob
        is someone this server has seen who is not there now. It was still sent (release 4.47)."""
        if not self.frame.settings.warn_not_here or not conn.channel:
            return
        found = ADDRESSED.match(text)
        if found is None:
            return
        nick = found.group(1)
        key = irc_lower(nick)
        here = conn.members.channels.get(irc_lower(conn.channel), {})
        if key in conn.seen and key not in here and key != irc_lower(conn.nick):
            self.frame.review.speak_now(f"{conn.seen[key][1]} is not in {conn.channel}.")

    def open_downloads(self) -> None:
        """/downloads: the folder files from file transfers go in."""
        folder = dcc.downloads_folder(self.frame.settings.dcc_folder)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(folder)
        except Exception:
            self.say(f"The downloads folder is {folder}")

    def speak_own(self, argument: str) -> None:
        """/speakown switches speaking your own messages on or off.
        /speakown on and /speakown off set it either way."""
        choice = argument.strip().lower()
        if choice not in ("", "on", "off"):
            self.say("Usage: /speakown, or /speakown on, or /speakown off")
            return
        on = not self.frame.settings.speak_own if not choice else choice == "on"
        self.frame.set_speak_own(on, announce=True)

    def repeat(self, argument: str) -> None:
        """/repeat [1 to 9] repeats that latest message, as Control+1 to 9 do;
        /repeat mention repeats the last mention, as Control+0 does."""
        choice = argument.strip().lower() or "1"
        review = self.frame.review
        if choice == "mention":
            review.repeat_mention()
        elif choice.isdigit() and 1 <= int(choice) <= 9:
            review.repeat_message(int(choice))
        else:
            self.say("Usage: /repeat and a number from 1 to 9, or /repeat mention")

    def speech(self, argument: str) -> None:
        """/speech switches speaking new messages on or off, as Alt+S does, and saves
        it (settings, Speech tab). /speech on and /speech off set it either way."""
        choice = argument.strip().lower()
        if choice not in ("", "on", "off"):
            self.say("Usage: /speech, or /speech on, or /speech off")
            return
        on = not self.frame.settings.speak_new if not choice else choice == "on"
        saved = self.frame.set_speak_new(on)
        what = "New messages will be spoken." if on else "New messages will not be spoken."
        what += "" if saved else " This could not be saved."
        self.frame.add_message(what)
        self.frame.review.speak_now(what)  # heard even when speaking was just switched off

    def hide_words(self, argument: str) -> None:
        """/hidewords words, off, or nothing to say them (release 3.44)."""
        say = self.frame.review.speak_now
        text = argument.strip()
        current = self.frame.settings.hidden_words
        if not text:
            if current:
                say(
                    "Channel messages with these words are hidden: " + ", ".join(current) + ".",
                    as_written=True,
                )
            else:
                say(
                    "No words hide messages. "
                    "/hidewords and words separated by commas hides messages with them."
                )
            return
        if text.lower() == "off":
            words: tuple[str, ...] = ()
            told = "No words hide messages now."
        else:
            words = clean_mention_words(text)
            if not words:
                say("Usage: /hidewords and words separated by commas, or /hidewords off.")
                return
            told = "Channel messages with these words are hidden: " + ", ".join(words) + "."
        saved = self.frame.change_settings(hidden_words=words)
        say(told if saved else told + " This could not be saved.", as_written=True)

    def speak_words(self, argument: str) -> None:
        """/speakwords number, off, or nothing to say it (release 3.40)."""
        say = self.frame.review.speak_now
        word = argument.strip().lower()
        current = self.frame.settings.speak_words
        if not word:
            if current:
                say(f"At most {current} words of a new message are said. /speakwords off says all of it.")
            else:
                say("All of each new message is said. /speakwords and a number, such as 40, says less.")
            return
        if word in ("off", "all", "0"):
            value, told = 0, "All of each new message is said again."
        elif word.isdigit() and MIN_SPEAK_WORDS <= int(word) <= MAX_SPEAK_WORDS:
            value = int(word)
            told = f"At most {value} words of a new message are said. Control+1 reads the latest in full."
        else:
            say(f"Give a number from {MIN_SPEAK_WORDS} to {MAX_SPEAK_WORDS}, such as /speakwords 40, or off.")
            return
        saved = self.frame.change_settings(speak_words=value)
        say(told if saved else told + " This could not be saved.")

    def hush(self, argument: str, add: bool) -> None:
        """/hush lists who is hushed, /hush name hushes someone, /unhush name undoes it
        (release 3.37): their channel messages are shown, but not spoken, unless they
        mention you. Private messages from them are still spoken."""
        hushed = self.frame.settings.hushed
        say = self.frame.review.speak_now
        words = argument.split()
        nick = words[0].lstrip("@+%&~") if words else ""
        timed = self.timed_hushes()
        if not nick:
            if not add:
                say("Usage: /unhush name")
            elif hushed or timed:
                names = [
                    *hushed,
                    *(f"{who} for {how_long(until - time.time())} more" for who, until in timed),
                ]
                say("Hushed: " + ", ".join(names) + ". /unhush and a name undoes one.")
            else:
                say("No one is hushed. /hush and a name keeps their messages quiet.")
            return
        if any(c in nick for c in "!@*?.#"):
            say("Type just the nickname, like /hush bob.")
            return
        seconds = parse_time(words[1]) if add and len(words) > 1 else None  # /hush bob 30m (release 7.8)
        if add and len(words) > 1 and seconds is None:
            say("Usage: /hush name, or /hush name and a time such as 30m. " + TIME_HELP)
            return
        key = irc_lower(nick)
        kept = tuple(name for name in hushed if irc_lower(name) != key)
        was_timed = any(key in each.hushed_until for each in self.frame.connections)
        for each in self.frame.connections:
            each.hushed_until.pop(key, None)
        if seconds is not None:
            until = time.time() + seconds
            for each in self.frame.connections:
                each.hushed_until[key] = (until, nick)
            at = datetime.fromtimestamp(until).strftime("%H:%M")
            say(
                f"{nick} is hushed for {how_long(seconds)}, until {at}, or until you close the program. "
                f"/unhush {nick} undoes it sooner."
            )
            return
        if not add and len(kept) == len(hushed) and was_timed:
            say(f"{nick} is spoken again.")
            return
        if add:
            saved = self.frame.change_settings(hushed=(*kept, nick)[-MAX_IGNORED:])
            told = f"{nick} is hushed: their messages are shown, but not spoken unless they mention you."
        elif len(kept) == len(hushed):
            say(f"{nick} is not hushed.")
            return
        else:
            saved = self.frame.change_settings(hushed=kept)
            told = f"{nick} is spoken again."
        say(told if saved else told + " This could not be saved.")

    def ignore(self, argument: str) -> None:
        """/ignore lists who you ignore. /ignore name adds someone."""
        ignored = self.frame.settings.ignored
        timed = self.timed_ignores()
        if not argument:
            names = [*ignored, *(f"{nick} for {how_long(until - time.time())} more" for nick, until in timed)]
            if names:
                self.say("You are ignoring: " + ", ".join(names) + ".")
            else:
                self.say("You are not ignoring anyone. Type /ignore and a name to start.")
            return
        words = argument.split()
        nick = words[0].lstrip("@+%&~")
        seconds = parse_time(words[1]) if len(words) > 1 else None  # /ignore bob 1h (release 3.67)
        if len(words) > 1 and seconds is None:
            self.say("Usage: /ignore name, or /ignore name and a time such as 1h. " + TIME_HELP)
            return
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
        if seconds is not None:
            until = time.time() + seconds
            for each in self.frame.connections:
                each.ignored_until[key] = (until, nick)
            at = datetime.fromtimestamp(until).strftime("%H:%M")
            self.say(
                f"Ignoring {nick} for {how_long(seconds)}, until {at}, or until you close the program. "
                f"/unignore {nick} undoes it sooner."
            )
            return
        for each in self.frame.connections:
            each.ignored_until.pop(key, None)  # for good now, not for a while
        if len(ignored) >= MAX_IGNORED:
            self.say(f"Your ignore list is full, at {MAX_IGNORED} names. Use /unignore to make room.")
            return
        saved = self.frame.set_ignored((*ignored, nick))
        note = "" if saved else " This could not be saved, so it lasts until you close the program."
        self.say(
            f"Ignoring {nick}. Nothing they send you will be shown or spoken. "
            f"/unignore {nick} undoes it.{note}"
        )

    def timed_hushes(self) -> list[tuple[str, float]]:
        """Who is hushed for a while (release 7.8): (nick, until), soonest first."""
        found: dict[str, tuple[str, float]] = {}
        for each in self.frame.connections:
            each.is_hushed("")  # forgets those whose time is up
            for key, (until, nick) in each.hushed_until.items():
                found[key] = (nick, until)
        return sorted(found.values(), key=lambda item: item[1])

    def timed_ignores(self) -> list[tuple[str, float]]:
        """Who is ignored for a while (release 3.67): (nick, until), soonest first."""
        found: dict[str, tuple[str, float]] = {}
        for each in self.frame.connections:
            each.is_ignored("")  # forgets those whose time is up
            for key, (until, nick) in each.ignored_until.items():
                found[key] = (nick, until)
        return sorted(found.values(), key=lambda item: item[1])

    def unignore(self, argument: str) -> None:
        """/unignore name takes someone off the ignore list."""
        if not argument:
            self.say("Usage: /unignore name. Type /ignore to hear who you ignore.")
            return
        nick = argument.split()[0].lstrip("@+%&~")
        key = irc_lower(nick)
        ignored = self.frame.settings.ignored
        kept = tuple(name for name in ignored if irc_lower(name) != key)
        if any(key in each.ignored_until for each in self.frame.connections) and len(kept) == len(ignored):
            for each in self.frame.connections:
                each.ignored_until.pop(key, None)
            self.say(f"No longer ignoring {nick}.")
            return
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

    def start_typing(self, command: str) -> None:
        """Put a command in the typing box for you to finish, in front of anything
        already typed, with the cursor just after it. Enter then runs it."""
        box = self.frame.input_box
        start = command.rstrip() + " "
        text = box.GetValue()
        if text.lower().startswith(start.lower()):
            text = text[len(start) :]
        typing_already = wx.Window.FindFocus() is box
        box.SetValue(start + text.lstrip())
        box.SetInsertionPoint(len(start))
        box.SetFocus()
        if typing_already:  # otherwise the screen reader says the box as it is focused
            self.frame.review.speak_now(start.strip())

    def is_command(self, name: str) -> bool:
        """Whether /name is a command: one of the program's, or a loaded script's."""
        name = name.lower()
        engine = self.frame.scripting.engine
        return (
            name in COMMANDS or name in CONNECTION_COMMANDS or (engine is not None and engine.has_alias(name))
        )

    def keys(self, argument: str) -> None:
        """/keys lists every shortcut key, /keys key says what one does, and
        /keys reset puts every key back as it came."""
        frame = self.frame
        if argument.lower() == "reset":
            saved = frame.set_key_bindings(())
            self.say("Every key is back as it came." + ("" if saved else " This could not be saved."))
            return
        table = key_table(frame.settings.key_bindings)
        if argument:
            key = parse_key(argument)
            if key is None:
                self.say(f"{argument} is not a key I know. Try something like Control+Shift+J or F5.")
                return
            command = next((c for k, c, _ in table if k == key), "")
            self.say(f"{spoken_key(key)}: {command}" if command else f"{spoken_key(key)} does nothing.")
            return
        for key, command, group in table:
            off = {"repeat": not frame.settings.repeat_shortcuts, "window": not frame.settings.buffers}
            note = " (off in settings)" if off.get(group) else ""
            frame.add_message(f"{spoken_key(key)}: {command}{note}")
        self.say(
            f"{len(table)} shortcut keys, each a line above: press Control Up to go through them. "
            "Three dots mean the command is put in the typing box for you to finish. "
            "Change one with /bind, or remove it with /unbind."
        )

    def bind(self, argument: str) -> None:
        """/bind key /command gives a key a command. End the command with three dots
        to have it put in the typing box instead of run."""
        usage = "Usage: /bind key /command, such as /bind Control+Shift+H /msg nickserv ..."
        key_text, slash, command = argument.partition("/")
        command = " ".join((slash + command).split())
        key = parse_key(key_text) if key_text.strip() else None
        if key is None or not command:
            self.say(
                usage if key_text.strip() == "" or not command else f"{key_text.strip()} is not a key I know."
            )
            return
        problem = refused(key)
        if problem:
            self.say(f"{problem} Choose another key.")
            return
        name = command[1:].split(" ", 1)[0]
        if not name or not self.is_command(name):
            self.say(f"/{name} is not a command. Type /help for the list.")
            return
        old = next((c for k, c, _ in key_table(self.frame.settings.key_bindings) if k == key), "")
        saved = self.frame.set_key_bindings(with_binding(self.frame.settings.key_bindings, key, command))
        was = f" It was {old}." if old and old != command else ""
        self.say(
            f"{spoken_key(key)} now does {command}{'' if command.endswith('.') else '.'}{was}"
            + ("" if saved else " This could not be saved.")
        )

    def unbind(self, argument: str) -> None:
        """/unbind key makes a key do nothing."""
        key = parse_key(argument) if argument else None
        if key is None:
            self.say(
                "Usage: /unbind key, such as /unbind Control+Shift+K"
                if not argument
                else f"{argument} is not a key I know."
            )
            return
        old = next((c for k, c, _ in key_table(self.frame.settings.key_bindings) if k == key), "")
        if not old:
            self.say(f"{spoken_key(key)} already does nothing.")
            return
        saved = self.frame.set_key_bindings(with_binding(self.frame.settings.key_bindings, key, ""))
        self.say(
            f"{spoken_key(key)} no longer does {old}. /keys reset puts every key back."
            + ("" if saved else " This could not be saved.")
        )

    def say_as(self, argument: str) -> None:
        """/sayas word = said as, /sayas remove word, or /sayas to list them (release 3.22).
        Its answers are spoken as written, so you hear the word itself."""
        frame = self.frame

        def say(text: str) -> None:
            frame.review.speak_now(text, as_written=True)

        pairs = frame.settings.say_as
        text = argument.strip()
        if not text:
            if not pairs:
                say("No words are said another way. /sayas word = how to say it adds one.")
            else:
                listed = "; ".join(f"{word} as {said or 'nothing'}" for word, said in pairs)
                say(f"{len(pairs)} said another way: {listed}.")
            return
        if text.lower().startswith("remove "):
            word = " ".join(text[len("remove ") :].split())
            if not any(w.lower() == word.lower() for w, _ in pairs):
                say(f"{word} is not on the list. /sayas lists them.")
                return
            saved = frame.change_settings(say_as=say_as.with_pair(pairs, word, None))
            done = f"{word} is said as written again."
        else:
            pair = say_as.parse_line(text)
            if pair is None:
                say(say_as.USAGE)
                return
            saved = frame.change_settings(say_as=say_as.with_pair(pairs, *pair))
            done = f"{pair[0]} is now said as {pair[1] or 'nothing'}."
        say(done if saved else done + " This could not be saved.")

    def speak_place(self, argument: str) -> None:
        """/speak all|mentions|off: what is spoken in the channel or conversation you are in.
        /speak on its own says which it is, and /speak next goes on to the next. /speak toggle
        (Control+Shift+9, release 9.2) turns it off, or back to what it was before."""
        choice = argument.strip().lower()
        if choice not in ("", "next", "toggle", *SPEECH_MODES):
            self.say(
                "Usage: /speak all, /speak mentions, /speak friends, /speak off, "
                "/speak next, or /speak toggle"
            )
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
            "friends": f"In {place}, only your friends and messages that mention you are spoken.",
        }
        if not choice:
            self.say(what[conn.speech_mode(place)] + " Change it with /speak all, mentions, friends or off.")
            return
        if choice == "next":  # the first three, as before release 6.4; friends goes on to all
            cycle = SPEECH_MODES[:3]
            mode = conn.speech_mode(place)
            current = cycle.index(mode) if mode in cycle else -1
            choice = cycle[(current + 1) % len(cycle)]
        key = (conn.profile.id, irc_lower(place))
        if choice == "toggle":
            mode = conn.chosen_speech_mode(place)
            choice = self.speech_before.pop(key, "all") if mode == "off" else "off"
            if choice == "off":
                self.speech_before[key] = mode
        saved = self.frame.set_place_speech(conn.profile.id, place, choice)
        self.say(what[choice] if saved else what[choice] + " This could not be saved.")

    def bouncer(self, argument: str, connection: ServerConnection | None = None) -> None:
        """/bouncer lists the networks on a soju bouncer; /bouncer add name adds one as a
        server of its own (release 2.9, network/bouncer.py)."""
        frame = self.frame
        conn = connection or frame.servers.active
        if conn is None or not conn.connected:
            self.say(NO_SERVER if conn is None else "Not connected right now.")
            return
        if not conn.bouncer.has_networks():
            self.say(
                f"{conn.name} has not offered a list of networks. That needs a soju bouncer, "
                "and Bouncers ticked in settings (Window tab) before connecting."
            )
            return
        word, _, rest = argument.partition(" ")
        if not word:
            conn.bouncer.ask(say=True)
            return
        if word.lower() != "add" or not rest.strip():
            self.say("Usage: /bouncer, which lists the networks, or /bouncer add and a network's name")
            return
        network = conn.bouncer.find(rest.strip())
        if network is None:
            self.say(f"The bouncer has no network called {rest.strip()}. Type /bouncer to list them.")
            return
        for profile in frame.settings.servers:
            if (profile.server, profile.port, profile.bouncer_network) == (
                conn.profile.server,
                conn.profile.port,
                network.ident,
            ):
                self.say(f"{network.name} is already a server of its own: {profile.name}.")
                return
        names = [profile.name for profile in frame.settings.servers]
        frame.add_server_profile(conn.bouncer.profile_for(network, names))

    def channel_noise(self, argument: str) -> None:
        """/channelnoise all|recent|none (release 2.6): which joins, leaves and nickname
        changes the channel you are in shows. On its own it says which; next goes on
        to the next, as Control+E does."""
        choice = argument.strip().lower()
        if choice not in ("", "next", *NOISE_MODES):
            self.say(
                "Usage: /channelnoise all, /channelnoise recent, /channelnoise none, or /channelnoise next"
            )
            return
        conn = self.frame.servers.active
        if conn is None:
            self.say(NO_SERVER)
            return
        place = conn.channel
        if not place or place[:1] not in "#&!+":
            self.say("You are not in a channel. Join one first.")
            return
        what = {
            "all": f"{place} shows everyone joining, leaving and changing nickname.",
            "recent": f"{place} shows joining, leaving and nickname changes only for people "
            "who talked there in the last 10 minutes, and a netsplit as one line.",
            "none": f"{place} hides joining, leaving and nickname changes, and shows a netsplit as one line.",
        }
        if not choice:
            self.say(what[conn.noise.mode(place)] + " Control E changes it.")
            return
        if choice == "next":
            current = NOISE_MODES.index(conn.noise.mode(place))
            choice = NOISE_MODES[(current + 1) % len(NOISE_MODES)]
        saved = self.frame.set_channel_noise(conn.profile.id, place, choice)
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
            frame.alerts.quit()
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
        elif command == "keys":
            self.keys(argument)
        elif command == "bind":
            self.bind(argument)
        elif command == "unbind":
            self.unbind(argument)
        elif command == "fingerprint":
            self.fingerprint()
        elif command == "repeat":
            self.repeat(argument)
        elif command in ("nextserver", "previousserver"):
            frame.servers.switch(1 if command == "nextserver" else -1)
        elif command == "people":
            frame.places.show_names()
        elif command == "jump":
            frame.places.jump()
        elif command in ("findnext", "findprevious"):
            frame.finding.next(-1 if command == "findnext" else 1)
        elif command == "when":
            frame.finding.say_time()
        elif command == "speech":
            self.speech(argument)
        elif command == "scriptsfolder":
            frame.scripting.open_folder()
        elif command == "downloads":
            self.open_downloads()
        elif command == "list":
            channel_list_dialog.open_list(frame, argument)
        elif command == "notify":
            frame.notify.command(argument, connection)
        elif command == "readlog":
            frame.log_reader.open(argument)
        elif command == "spell":
            frame.spelling.command(argument)
        elif command == "actions":
            actions_dialog.open_actions(frame, argument)
        elif command == "addline":
            frame.several.add_line()
        elif command == "reply":
            frame.message_choice.reply(argument)
        elif command == "react":
            frame.message_choice.react(argument)
        elif command == "deletemessage":
            frame.message_choice.delete(argument)
        elif command == "thread":
            frame.message_choice.thread()
        elif command == "unreact":
            frame.message_choice.unreact(argument)
        elif command == "savemessage":
            frame.saved.save()
        elif command == "saved":
            frame.saved.open()
        elif command == "channelnoise":
            self.channel_noise(argument)
        elif command == "missed":
            frame.missed.open()
        elif command == "bold":
            frame.formatting.bold()
        elif command == "colour":
            frame.formatting.colour(argument)
        elif command == "backup":
            frame.backups.back_up(argument)
        elif command == "restore":
            frame.backups.restore(argument)
        elif command == "bouncer":
            self.bouncer(argument, connection)
        elif command == "channelsettings":
            channel_settings_window.command(frame, argument, connection)
        elif command == "info":
            whois_window.command(frame, argument, connection)
        elif command == "profile":
            whois_window.profile_command(frame, argument, connection)
        elif command == "sayas":
            self.say_as(argument)
        elif command == "remind":
            frame.reminders.remind(argument)
        elif command == "later":
            frame.reminders.later(argument)
        elif command == "reminders":
            frame.reminders.command(argument)
        elif command == "channelwords":
            channel_words.command(frame, argument)
        elif command == "tell":
            tell_support.command(frame, argument)
        elif command == "channelvoice":
            channel_voice.command(frame, argument)
        elif command == "exportsaved":
            frame.saved.export(argument)
        elif command == "answer":
            answer.command(frame, argument)
        elif command == "peek":
            frame.peek.command(argument)
        elif command == "phrase":
            phrases.command(frame, argument)
        elif command == "quiethours":
            quiet_hours.command(frame, argument)
        elif command in ("hush", "unhush"):
            self.hush(argument, command == "hush")
        elif command == "speakwords":
            self.speak_words(argument)
        elif command == "personsound":
            person_sounds.command(frame, argument)
        elif command == "last":
            last_said.command(frame, argument)
        elif command == "lastgo":
            frame.review.last_go(argument)
        elif command in ("betweenback", "betweennext"):
            frame.review.step_between(-1 if command == "betweenback" else 1)
        elif command == "myquestion":
            frame.review.my_question()
        elif command == "linkthis":
            word = argument.strip()
            if word and not word.isdigit():
                frame.review.speak_now("Usage: /linkthis, or /linkthis and which link, such as 2.")
            else:
                frame.review.link_this(int(word) if word else 1)
        elif command == "hidewords":
            self.hide_words(argument)
        elif command == "channelnote":
            channel_notes.command(frame, argument)
        elif command == "personnote":
            person_notes.command(frame, argument)
        elif command == "notethis":
            frame.review.note_this(argument)
        elif command == "personvoice":
            person_voice.command(frame, argument)
        elif command == "answeredby":
            frame.review.answered_by()
        elif command == "seen":
            seen_stats.seen(frame, argument)
        elif command == "stats":
            seen_stats.stats(frame, argument)
        elif command == "snooze":
            snooze.command(frame, argument)
        elif command == "length":
            message_length.command(frame)
        elif command == "fix":
            fix_quote_active.fix(frame, argument)
        elif command == "active":
            fix_quote_active.active(frame, argument)
        elif command == "cite":
            fix_quote_active.quote(frame)
        elif command == "where":
            where_pins.where(frame)
        elif command == "oldtopic":
            where_pins.old_topic(frame)
        elif command in ("pin", "unpin", "pinned"):
            where_pins.pin(frame, command, argument)
        elif command == "lag":
            lag_calc_dice.lag(frame)
        elif command == "calc":
            lag_calc_dice.calc(frame, argument)
        elif command == "roll":
            lag_calc_dice.roll(frame, argument)
        elif command == "pick":
            lag_calc_dice.pick(frame, argument)
        elif command == "typing":
            typing_speed_catchup.typing(frame)
        elif command in ("faster", "slower"):
            typing_speed_catchup.change_speed(
                frame, typing_speed_catchup.RATE_STEP * (1 if command == "faster" else -1)
            )
        elif command == "catchup":
            frame.catchup.command()
        elif command == "snoozeall":
            snooze_from_copy.snooze_all(frame, argument)
        elif command == "from":
            snooze_from_copy.from_person(frame, argument)
        elif command == "copylast":
            snooze_from_copy.copy_last(frame, argument)
        elif command == "letters":
            letters_comings.letters(frame, argument)
        elif command == "joined":
            letters_comings.joined(frame, argument)
        elif command == "busiest":
            busiest_whoami_nicks.busiest(frame, argument)
        elif command == "whoami":
            busiest_whoami_nicks.whoami(frame)
        elif command == "nicks":
            busiest_whoami_nicks.nicks(frame, argument)
        elif command == "namelast":
            frame.review.name_last()
        elif command == "mentioned":
            mentioned_away_uptime.mentioned(frame)
        elif command == "keyhelp":
            key_help_news.toggle(frame)
        elif command == "emoji":
            emoji_support.emoji_command(frame, argument)
        elif command == "whatsnew":
            key_help_news.say_whats_new(frame)
        elif command == "takeback":
            self.waiting.take_back(asked=True)
        elif command == "sendwait":
            self.waiting.set_wait(argument)
        elif command == "autofix":
            autofix_capital.autofix_command(frame, argument)
        elif command == "shareclient":
            mentioned_away_uptime.share_client(frame)
        elif command == "awaylist":
            mentioned_away_uptime.away_list(frame)
        elif command == "uptime":
            mentioned_away_uptime.uptime(frame)
        elif command == "readall":
            read_all.command(frame)
        elif command == "back":
            back_place.command(frame)
        elif command == "topicwho":
            topic_count_stopwatch.topic_who(frame)
        elif command == "count":
            topic_count_stopwatch.count(frame, argument)
        elif command == "stopwatch":
            frame.stopwatch.command(argument)
        elif command == "clock":
            clock_rejoin_ops.clock(frame)
        elif command == "rejoin":
            clock_rejoin_ops.rejoin(frame)
        elif command == "ops":
            clock_rejoin_ops.ops(frame)
        elif command == "random":
            random_soundsoff.pick(frame)
        elif command == "soundsoff":
            random_soundsoff.sounds_off(frame, argument)
        elif command == "closeall":
            closeall_topwords_clear.close_all(frame)
        elif command == "topwords":
            closeall_topwords_clear.top_words(frame)
        elif command == "clear":
            closeall_topwords_clear.clear(frame)
        elif command == "waitfor":
            waitfor_created_whosaid.wait_for(frame, argument)
        elif command == "created":
            waitfor_created_whosaid.created(frame)
        elif command == "whosaid":
            waitfor_created_whosaid.who_said(frame, argument)
        elif command == "sayagain":
            again_awayfor_lastprivate.say_again(frame)
        elif command == "awayfor":
            again_awayfor_lastprivate.away_for(frame, argument)
        elif command == "lastprivate":
            again_awayfor_lastprivate.last_private(frame)
        elif command == "quietest":
            quietest.quietest(frame)
        elif command in ("nowplaying", "np"):
            now_playing.now_playing(frame, argument)
        elif command == "media":
            now_playing.media(frame, argument)
        elif command == "songs":
            now_playing.songs(frame)
        elif command == "until":
            until_clock.until(frame, argument)
        elif command == "todo":
            todo_list.todo(frame, argument)
        elif command == "convert":
            unit_convert.convert(frame, argument)
        elif command == "battery":
            battery_volume.battery(frame)
        elif command == "volume":
            battery_volume.volume(frame, argument)
        elif command == "slap":
            slap.slap(frame, argument)
        elif command == "pc":
            pc_flip_wifi.pc(frame)
        elif command == "flip":
            pc_flip_wifi.flip(frame, argument)
        elif command == "wifi":
            pc_flip_wifi.wifi(frame)
        elif command == "days":
            time_tools.days(frame, argument)
        elif command == "pomodoro":
            frame.pomodoro.command(argument)
        elif command == "breathe":
            frame.breathe.command(argument)
        elif command == "countdown":
            frame.countdown.command(argument)
        elif command == "moon":
            countdown_moon_morse.moon(frame)
        elif command == "morse":
            frame.morse.command(argument)
        elif command == "follow":
            word = argument.strip().lower()
            if word in ("", "back", "next"):
                frame.review.follow(1 if word == "next" else -1)
            else:
                frame.review.speak_now(
                    "Usage: /follow steps back through one person's messages, /follow next forward."
                )
        elif command == "topics":
            where_pins.topics(frame)
        elif command in ("oldest", "newest"):
            frame.review.go_to_end(command == "newest")
        elif command in ("mentionback", "mentionnext"):
            frame.review.step_mention(1 if command == "mentionnext" else -1)
        elif command in ("tenback", "tennext"):
            frame.review.step_ten(1 if command == "tennext" else -1)
        elif command in ("firstback", "firstnext"):
            frame.review.step_first(1 if command == "firstnext" else -1)
        elif command in ("mineback", "minenext"):
            frame.review.step_mine(1 if command == "minenext" else -1)
        elif command in ("actionback", "actionnext"):
            frame.review.step_action(1 if command == "actionnext" else -1)
        elif command in ("longback", "longnext"):
            frame.review.step_long(1 if command == "longnext" else -1)
        elif command in ("gapback", "gapnext"):
            frame.review.step_gap(1 if command == "gapnext" else -1)
        elif command in ("toback", "tonext"):
            frame.review.step_to(1 if command == "tonext" else -1)
        elif command == "jointhis":
            frame.review.join_this()
        elif command == "usethis":
            frame.review.use_this()
        elif command == "namethis":
            frame.review.name_this()
        elif command == "answered":
            frame.review.answered()
        elif command == "unanswered":
            frame.review.unanswered()
        elif command == "talkers":
            frame.review.talkers()
        elif command in ("askedback", "askednext"):
            frame.review.step_asked(1 if command == "askednext" else -1)
        elif command in ("opback", "opnext"):
            frame.review.step_operator(1 if command == "opnext" else -1)
        elif command in ("friendback", "friendnext"):
            frame.review.step_friend(1 if command == "friendnext" else -1)
        elif command == "sincemine":
            frame.review.since_mine()
        elif command in ("linkback", "linknext"):
            frame.review.step_link(1 if command == "linknext" else -1)
        elif command in ("questionback", "questionnext"):
            frame.review.step_question(1 if command == "questionnext" else -1)
        elif command in ("speakerback", "speakernext"):
            frame.review.step_speaker(1 if command == "speakernext" else -1)
        elif command == "position":
            frame.review.speak_now(frame.review.position_text())
        elif command == "mark":
            frame.review.mark()
        elif command == "gomark":
            frame.review.go_to_mark()
        elif command == "answerthis":
            frame.review.answer_this()
        elif command == "copythis":
            frame.review.copy_this()
        elif command == "openthis":
            word = argument.strip()
            if word and not word.isdigit():
                frame.review.speak_now("Usage: /openthis, or /openthis and which link, such as 2.")
            else:
                frame.review.open_this(int(word) if word else 1)
        elif command == "aboutthis":
            frame.review.about_this()
        elif command == "privatethis":
            frame.review.private_this()
        elif command == "forwardthis":
            frame.review.forward_this(argument)
        elif command == "readon":
            frame.review.read_on()
        elif command == "ago":
            seconds = since_clock(argument) if argument.strip().lower().startswith("at ") else None
            if seconds is None and argument.strip().lower().startswith("at "):
                frame.review.speak_now("Usage: /ago at and a time of day. " + CLOCK_HELP)
                return
            if seconds is None:
                seconds = parse_time(argument.strip())
            if seconds is None:
                frame.review.speak_now(
                    "Usage: /ago and how long, such as /ago 10m, or /ago at 14:00. " + TIME_HELP
                )
            else:
                frame.review.ago(seconds)
        elif command == "return":
            frame.review.go_back()
        elif command == "gothere":
            frame.review.go_there()
        elif command == "register":
            register_dialog.open_register(frame)
        elif command == "update":
            frame.updates.command(argument)
        elif command in ("servers", "server", "connect", "disconnect"):
            frame.servers.command(command, argument)
        elif command in ("links", "copylink", "openlink"):
            frame.links.command(command, argument)
        elif command in ("sound", "soundpack", "soundsfolder", "soundvolume", "channelsound"):
            frame.sound_choices.command(command, argument)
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
                self.say(self.did_you_mean(command) or "Unknown command. Type /help for the list.")
