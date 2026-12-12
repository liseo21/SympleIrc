# Simple irc client, version 9.5

An accessible IRC client for Windows, built for NVDA users. It can be connected
to several IRC servers at the same time.

## How to run it

The easy way: run SimpleIRC-9.5-setup.exe, which installs the program and puts
it in the Start menu. Or run SimpleIRC.exe from the release zip, without
installing. Either needs nothing else.
USER-GUIDE.md explains how to use the program.

From this source code instead:
1. Open a Command Prompt in this folder.
2. Type:  'uv run simple-irc'   and press Enter.


You need Python 3.13 or newer, plus uv installed. You can install uv as follows.
- windows: Type 'winget install uv'
- Mac: Type 'brew install python3 uv'
    
The first time it runs, it asks for your nickname.

Your settings, sounds and scripts are kept in the SimpleIRC folder inside
AppData. They are not in this folder, so a new version keeps them. Settings
from older versions, which had one server, are carried over automatically.

## Sound packs
    
    A sound pack is a folder inside the sounds folder (/soundsfolder opens it),
    holding WAV files named after the sounds: message.wav, mention.wav,
    private.wav, join.wav, leave.wav, connect.wav, disconnect.wav, notify.wav, sent.wav,
    notice.wav, invite.wav, kicked.wav, dcc.wav, reply.wav and reaction.wav. A pack
    needs only the ones you want to change; the rest play the standard sound.
    The folder's name is the pack's name. Swap a file and it plays next time.
    F6, or /soundpack next, goes to the next pack. F7, or /sound join next,
    and F8, or /sound leave next, choose the sounds for people joining and
    leaving, including off. /sound on its own says every sound. The settings
    window's Sounds tab lists every sound, and plays each as you move to it.
    Control+F7 and Control+F8 make the pack quieter and louder; Control+F6
    makes the channel you are in play every sound, quieter, only mentions, or
    none. A pack can be a zip file put in the sounds folder: only its WAV files
    are taken, straight into the new pack's folder.

## IRCV3
    
    Servers with IRCv3 are asked what they can do as you connect. Without you
    doing anything: each line shows the time the server sent it, the people
    list shows everyone's ranks and who is away, and someone's address
    changing no longer looks like them leaving and coming back.
    /caps says what is switched on. F9, or /history, asks for the latest
    messages where you are talking. Control+F2, or /thread, shows a message
    and its replies in a window. In settings there are nineteen IRCv3
    choices, each off until you switch it on and each on the tab it belongs
    with: fetch history when you join, show your messages as the server
    sends them back, send long and pasted messages as one message, replies
    (F2), reactions (Shift+F2), deleting your messages
    (Control+Shift+Delete), say the server's warnings and notes, follow
    a channel the server renames, register nicknames the server's own way,
    change your real name with /setname, and people's profiles with
    Control+F12 (Window), say when someone is typing to you, count replies
    and reactions to your messages as mentions, say when people sign in to
    or out of their accounts, say invites to other people, say "(bot)"
    after a bot's name, and say which channel a private message is about
    (Speech),
    and let people see when you type and share where you have read up to
    with your other devices (Privacy).

## Links
    
    In settings, on the Speech tab, you can have links said as just their
    site, such as "link to example.com", instead of the whole address.
    Every web address people post (in channels, private messages, actions,
    notices and topics) is remembered, newest first, up to 200. A link that
    comes up again moves to the top.
    Control+L              opens the Links window: pick a link, then Copy
                           (the default, so Enter copies) or Open in browser
    Control+Shift+C        copies the newest link at once
    /links                 same as Control+L
    /copylink [n]          copies the nth newest link (/copylink 2 is the second)
    /openlink [n]          opens the nth newest link in your browser
    Only ordinary http and https web pages are ever opened, and never without
    you choosing to. Your own messages are not collected.

## Signing in to a server

    Some servers and channels need you to be signed in to your account. In
    settings, edit the server and fill in the login name (leave it blank to
    use your nickname) and the password. It signs in as it connects, before it
    joins your channels. A server with no password is not signed in to.
    The password is locked by Windows before it is saved, so only you, signed
    in to Windows on this computer, can read it. It is never shown, spoken or
    written to the log. After moving to a new computer, type it again.
    "Sign in without sending my password" (Alt+H), off at first, uses SCRAM
    where the server offers it, so the password is proved, never sent.
    "Accept this server's own certificate" (Alt+A), off at first, lets you use
    a server whose certificate nobody vouches for: it is remembered the first
    time, and refused if it changes. /forgetcertificate forgets it.
    /servercertificate says the whole fingerprint of the server's certificate.
    "Lock each server's commands sent after connecting, and channel passwords"
    (Privacy tab, Alt+O), off at first, locks those by Windows as well.

## Several servers
    
	Control+comma opens settings. The Servers list there has Add, Edit and Remove.
    /servers               lists your servers and whether each is connected
    /server name           switch to a server (the start of the name is enough)
    Control+Page Down      next server
    Control+Page Up        previous server
    /connect [name]        connect a server that is not connected
    /disconnect [name]     disconnect a server, and do not reconnect it
Typing and commands like /join go to the server you are on. With more than one
server, every message starts with its server's name, such as "Libera, bob: hi".

## Separate windows (optional)

Normally every message is in the one Messages list. If you prefer, switch on
"Separate windows" in settings (Alt+B there). Then each server has a status
window, and each channel and private conversation has its own, as in other
IRC programs. All messages, the single list, is still first.
    Alt+N                  the Windows list, with how many new messages each has
    Control+Tab            next window (Control+Shift+Tab: the one before)
    Alt+1 to Alt+9         straight to a window
    /windows               lists them; /window name or number goes to one
    /close                 closes the window you are in
The window you are in is where you type. Going to a channel any other way,
such as /channel or Control+J, takes you to its window. Another setting
(Alt+Y) speaks only the window you are in, plus mentions and private messages.

## The people list (optional)

Control+N always opens a window listing who is in the channel. If you would
rather have the list there all the time, switch on "Show the people in the
channel you are in" in settings (Alt+I there). It sits beside the messages.
    Alt+P                  the people list, such as "alice, operator"
    Enter                  puts the name you are on in the typing box
    Control+Q              talk privately with them (you go to the conversation)
    Control+P              a private message to them: /msg and their name go in the
                           typing box, and you stay where you are
    Applications key       a menu: talk privately, private message, who is this, insert the name,
                           make or remove an operator, give or take voice, kick
While you are in the list it stays still, so people coming and going do not
move you. It catches up when you leave it.

## Which file does what

The program lives in src\simple_irc, in five folders. Paths below start there.

Start here
    main.py (in this folder)  Starts the program. Run this file.
    build_exe.py (in this folder) Builds SimpleIRC.exe, the release zip and the
                              installer, in dist.
    installer.iss (in this folder) The installer, for Inno Setup 6.
    USER-GUIDE.txt, RELEASE-NOTES.txt, LICENSE.txt, THIRD-PARTY-NOTICES.txt
                              Go in the release, beside SimpleIRC.exe.
    check.py (in this folder) Runs every check on the code (for changing the code).
    release_check.py          Runs the real program against a pretend server and
                              checks everything works together (before a release).
    __main__.py          What main.py runs: makes the window and starts it.
    ui\main_window.py    The window itself. Joins all the pieces together.
    ui\first_run.py      The first time: asks for your nickname, a network and a channel.
    app_info.py          The version number and window title.

protocol: reading IRC
    message.py           Splitting one line from the server into its parts.
    irc_protocol.py      Formatting codes, mentions, splitting long messages, channel names.
    links.py             Finding web addresses in text.

network: one server
    server_connection.py One connection to one server: its nickname and channels.
                         Connecting, noticing a dead connection, reconnecting.
    event_loop.py        The network thread, which looks after every server's connection.
    capabilities.py      Asking the server what it can do (IRCv3) as you connect.
    sasl_login.py        Signing in to your account while connecting.
    scram.py             Signing in without sending your password (SCRAM).
    multiline.py         Long and pasted messages as one message (IRCv3 multiline).
    message_refs.py      Which message is which: each message's ID (IRCv3).
    message_actions.py   Replies, reactions and deleting messages, on the server.
    server_notes.py      The server's warnings and notes (IRCv3 FAIL, WARN and NOTE), in words.
    channel_rename.py    Following a channel the server renames (IRCv3).
    account_registration.py  Registering the server's own way, and /verify (IRCv3).
    profiles.py          People's profiles, such as pronouns and status (IRCv3 metadata).
    known_certificates.py Servers' own certificates you accepted, remembered.
    ctcp.py              Answering CTCP requests, such as "which client are you using?"
    whois_info.py        A /whois answer gathered into one record, and read as lines.
    channel_noise.py     Control+E: which joins and leaves a channel shows, and netsplits.
    channel_settings.py  Control+R: a channel's topic, modes and bans, and the lines to change them.
    bouncer.py           ZNC and soju: quiet playback, *status, and soju's list of networks.
    dcc.py               File transfers and direct chats (DCC), off until switched on,
                         and carrying on with files that stopped part way.
    channel_list.py      The server's list of channels, collected as it arrives.
    notify.py            The friends list: who is online, by MONITOR or ISON.
    tells.py             /tell: a message sent to someone when they are next seen.
    link_titles.py       Saying the title of a web page someone links to, if you choose.
    irc_events.py        What happens for each message, join, part, kick, invite ...
    connection_commands.py  The commands for one server (/join, /part, /nick, /msg ...).

ui: the window, and what you hear
    main_window.py       The window itself.
    typed_commands.py    Pressing Enter, and the commands for the whole program.
    servers_support.py   The list of servers, switching, /server /servers /connect /disconnect.
    links_support.py     Remembering links, copying and opening them, /links /copylink /openlink.
    links_dialog.py      The Links window.
    channel_list_dialog.py  The channel list window, F11 and /list.
    actions.py           Every action the program can do, said in words.
    actions_dialog.py    Control+K: finding an action by name, and doing it.
    network_choice.py    Choosing a network from the list, and a channel to start in.
    register_dialog.py   /register: registering your nickname with NickServ, or the server.
    whois_window.py      Control+I and /info: who someone is, in a window, with buttons;
                         and Control+F12 and /profile: someone's profile.
    notify_support.py    /notify and F4: changing the friends list, and who is on.
    review_buffer.py     Repeating and reviewing messages: Ctrl+1 to 9, Ctrl+arrow keys, Alt+Shift+Home and End, /position, /mark, /openthis, /readon.
    buffers_support.py   Separate windows for each server, channel and conversation.
    people_support.py    The people list beside the messages, and its menu.
    alerts.py            Windows notifications, the taskbar button and the system tray.
    auto_away.py         Marking you away when you have not used the computer for a while.
    log_reader.py        Control+O: reading and searching the chat logs in the program.
    missed.py            Control+M: the mentions and private messages you missed.
    paste_lines.py       Pasting several lines, and Control+Enter to keep a line.
    message_choice.py    F2, Shift+F2, Control+Shift+Delete: the message to reply
                         to, react to or delete, and the message list's menu.
    thread_window.py     Control+F2 and /thread: a message and its replies, in a window.
    saved_window.py      Control+F11 and Shift+F11: saving messages, the saved list, and
                         exporting them to a text file (/exportsaved).
    reminders.py         /remind, /later and /reminders: reminders, and sending later,
                         at a time of day or repeating, and kept if you choose.
    channel_words.py     Control+Shift+F6 and /channelwords: mention words for one channel.
    channel_voice.py     Control+Shift+F7 and /channelvoice: a Windows voice for one channel.
    tell_support.py      Control+Shift+F8 and /tell, typed.
    answer.py            Control+Shift+F9 and /answer: answer your last private message.
    peek.py              Control+Shift+F12 and /peek: another channel's last messages.
    phrases.py           /phrase and Alt+Shift+1 to 9: saved phrases.
    quiet_hours.py       /quiethours: quiet mode by itself between two times.
    topic_on_move.py     A channel's topic said when you go to it, if you choose.
    person_sounds.py     /personsound: a sound of their own for one person.
    last_said.py         /last: what someone last said, and where.
    seen_stats.py        /seen and /stats: when someone was last around, how busy a channel is.
    snooze.py            /snooze: only mentions spoken in a channel for a while.
    message_length.py    /length and Alt+Shift+L: how long the message you are typing is.
    fix_quote_active.py  /fix, /active and /cite (Alt+Shift+Q).
    where_pins.py        /where (Alt+Shift+W), /oldtopic, and favourites with /pin (Alt+Shift+P).
    lag_calc_dice.py     /lag, /calc, /roll and /pick.
    typing_speed_catchup.py  /typing, /faster and /slower (Alt+Shift+F and S), and /catchup.
    snooze_from_copy.py  /snoozeall, /from, and /copylast (Alt+Shift+C).
    letters_comings.py   /letters and /joined.
    busiest_whoami_nicks.py  /busiest, /whoami and /nicks.
    mentioned_away_uptime.py  /mentioned (Alt+Shift+M), /awaylist and /uptime.
    read_all.py          /readall (Alt+Shift+R): every channel marked read.
    back_place.py        /back (Alt+Shift+B): the channel you were in before.
    topic_count_stopwatch.py  /topicwho, /count and /stopwatch.
    clock_rejoin_ops.py  /clock (Alt+Shift+T), /rejoin and /ops.
    random_soundsoff.py  /random, and /soundsoff (Alt+Shift+O) for a while.
    closeall_topwords_clear.py  /closeall, /topwords and /clear.
    waitfor_created_whosaid.py  /waitfor, /created and /whosaid.
    again_awayfor_lastprivate.py  /sayagain (Alt+Shift+A), /awayfor and /lastprivate.
    quietest.py          /quietest: your channels, quiet longest first.
    now_playing.py       /nowplaying and /np: what Spotify, YouTube and others play;
                         your own words for it, hearing song changes, /media
                         (with shuffle, repeat, where, forward, rewind and sleep),
                         and /songs.
    until_clock.py       /until: how long until a time.
    todo_list.py         /todo: your own to-do list, kept between runs.
    unit_convert.py      /convert: units, with no internet.
    battery_volume.py    /battery, and /volume: the computer's own volume.
    slap.py              /slap: the large trout, or your own words.
    pc_flip_wifi.py      /pc, /flip and /wifi.
    time_tools.py        the time every hour, /days, and /pomodoro.
    breathe.py           /breathe: a calm breathing guide.
    countdown_moon_morse.py  /countdown, /moon and /morse.
    channel_notes.py     /channelnote: a note of your own for a channel.
    drafts.py            half-typed text kept for each channel, if you choose.
    backup_support.py    /backup and /restore, and the Servers tab's buttons for them.
    formatting.py        Control+B and Control+G: bold and colours in what you type.
    channel_settings_window.py  Control+R: the channel settings window.
    spelling.py          Control+D: the misspelt words in the typing box, and suggestions.
    update_check.py      Once a day, whether a new version is out, where there is an
                         address to ask at (UPDATE_ADDRESS in app_info.py).
    windows_spelling.py  The spell checker built into Windows, reached through ctypes.
    shortcuts.py         The keyboard shortcuts.
    speech.py            Speaking through NVDA.
    sounds.py            The sounds, made by the program, finding sound packs, their
                         volume, and unpacking packs from zip files.
    sound_support.py     Choosing sounds: /soundpack /sound /soundsfolder.
    settings_dialog.py   The settings window, in tabs, with the list of servers.
    server_dialog.py     The window for adding or changing one server.
    scripts_support.py   Loading scripts, running events, /load /unload /reload.

settings
    settings_store.py    Defaults, loading and saving, the list of servers.
    paths.py             Where your files are kept.
    saved_messages.py    The messages you saved, kept in saved_messages.json.
    say_as.py            Words and names said another way (/sayas, the Speech tab).
    networks.py          The list of well-known networks: the one place to update them.
    sound_choices.py     Which sound each event plays, as kept in your settings.
    dcc_choices.py       The DCC tab's folder, ports and address, checked.
    log.py               The connection log.

scripting: the mIRC-style extensions
    script_host.py       What scripts are allowed to do. The sample script lives here.
    mirc_parser.py       Reading a .mrc file.
    mirc_engine.py       Running scripts: events, conditions, variables, filling in.
    mirc_commands.py     The commands a script can use (msg, echo, set, timer ...).
    mirc_functions.py    The $functions a script can use ($len, $calc, $gettok ...).
    mirc_common.py       Shared helpers and the safety limits for scripts.

## If you want to change something
    
	A keyboard shortcut ...... settings\key_bindings.py (DEFAULT_KEYS). Every key runs
                               a slash command, so write the command first
                               (ui\typed_commands.py), then add (key, "/command").
                               End it with " ..." to put it in the typing box
                               instead. ui\shortcuts.py makes the keys. A test
                               refuses a key without a command, or one typing needs.
    A sound .................. ui\sounds.py (SOUND_NOTES)
    How long before a dead connection is noticed ... network\server_connection.py (top of file)
    A default setting ........ settings\settings_store.py (DEFAULT_SETTINGS)
    The default server ....... settings\settings_store.py (DEFAULT_PROFILE)
    What a script may do ..... scripting\mirc_commands.py (each command is cmd_NAME)
    A script $function ....... scripting\mirc_functions.py (each one is fn_NAME, listed in FUNCTIONS)
    What is spoken for an event ... network\irc_events.py
    A CTCP reply ............. network\ctcp.py
    What a DCC offer may be .. network\dcc.py (safe_name, address_problem, RISKY)
    What counts as a link .... protocol\links.py
    How sign in works ........ network\sasl_login.py
    A command for one server . network\connection_commands.py
    A command for the whole program ... ui\typed_commands.py

## Running the tests

From this folder (the one with README.txt in it), type:
    python -m unittest discover -s tests
Nothing extra needs installing, and no window appears. The tests use a throwaway
folder, never your real settings, and a fake IRC server on your own computer.
Three of them do what audits used to do by hand, on every run:
  test_wiring.py      the pieces are joined up: every command in /help is
                      handled, every table points at real code, and the
                      parts fit each other.
  test_window.py      the real window, built hidden: every command, shortcut,
                      menu item and checkbox does something, and every box
                      has a label and its own Alt key.
  test_robustness.py  awkward and hostile input for every server event,
                      command, script command, script function and setting.
A new command, event, function, setting or box is covered automatically.

## Tools for changing the code (optional)

The project's details, what it needs and how its tools are set up are in
pyproject.toml. To set up the tools once, from this folder:
    python -m venv --system-site-packages .venv
    .venv\Scripts\python -m pip install pytest ruff "pyright[nodejs]"
Then:
    .venv\Scripts\python check.py    runs every check below, then says which passed
    .venv\Scripts\python check.py --fix   the same, but first tidies what it can
    .venv\Scripts\python release_check.py   the real program, start to finish, on its own;
                                            the window shows for a few seconds
    .venv\Scripts\python -m pytest     runs the tests, with a tidier report
    .venv\Scripts\ruff check           points out style problems and likely mistakes
    .venv\Scripts\ruff format          tidies the layout of the code
    .venv\Scripts\pyright              checks the code for type mistakes
The .venv folder is only for these tools. The program itself does not need it.

## Building the release
    
.venv\Scripts\python -m pip install pyinstaller    once
    winget install JRSoftware.InnoSetup               once, for the installer
    .venv\Scripts\python build_exe.py                  makes dist\SimpleIRC-3.2, its zip,
                                                      and SimpleIRC-9.1-setup.exe
It tests the new SimpleIRC.exe before it finishes. Without Inno Setup it makes
only the folder and the zip.

## Licence

MIT; see LICENSE.txt. What it is built with is in THIRD-PARTY-NOTICES.txt.

See CHANGELOG.md for the full history of the project.
