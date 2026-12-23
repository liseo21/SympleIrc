# WHICH FILE DOES WHAT

The program lives in src\simple_irc, in five folders. Paths below start there.

Start here

    main.py (project folder)  Starts the program. Run this file.
    build_exe.py (project folder) Builds SimpleIRC.exe, the release zip and the
                              two installers, in dist.
    SimpleIRC.manifest (project folder) Tells Windows the program draws sharply at any
                              screen scale. build_exe.py puts it in SimpleIRC.exe.
    installer.iss (project folder) The installer, for Inno Setup 6.
    installer-portable.iss (project folder) The portable installer (release 9.77).
    tools/portable/portable.txt It puts this beside the program, which makes it portable.
    third-party-licences (project folder) Licences of software inside Python, wxPython
                              and cryptography, copied into each download (release 9.75).
    build_linux.py (project folder) Builds the Linux release, a .tar.gz, inside
                              Docker (release 9.51), in dist.
    SimpleIRC-linux.spec, tools/linux-build/  What it builds with: the Debian it
                              builds in, and install.sh, which goes in the release.
    USER-GUIDE.md, RELEASE-NOTES.md, LICENSE.md, THIRD-PARTY-NOTICES.md
                              Go in the release, beside SimpleIRC.exe.
    docs/guide/               The user guide, one file for each topic.
    join_guide.py (project folder) Makes USER-GUIDE.md from docs/guide.
    CHANGELOG.md              The change log, a section for each version.
    check.py (project folder) Runs every check on the code (for changing the code).
    release_check.py          Runs the real program against a pretend server and
                              checks everything works together (before a release).
    .github/workflows/tests.yml Runs the tests on GitHub, on Windows, macOS and
                              Linux, for pull requests and pushes to main and dev.
    .github/workflows/build.yml Builds the release files on GitHub, for Windows and
                              Linux, after a push to dev or when you choose Run
                              workflow. It publishes nothing.
    .github/workflows/mac-again.yml Starts the Mac tests on GitHub again, up to three
                              times, when GitHub had no free Mac for them.
    update_prs.py (project folder) Brings open pull requests up to date with main, and
                              the version in your "latest release" comments (after
                              every push to main and every release). Also your
                              comments on merged ones it is told to follow: 24.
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
    proxy.py             A server's proxy, such as Tor. The python-socks package talks to it (9.70).
    scram.py             Signing in without sending your password (SCRAM).
    multiline.py         Long and pasted messages as one message (IRCv3 multiline).
    message_kinds.py     What kind each message is, so it goes in the right reading buffer.
    message_refs.py      Which message is which: each message's ID (IRCv3).
    message_actions.py   Replies, reactions and deleting messages, on the server.
    server_notes.py      The server's warnings and notes (IRCv3 FAIL, WARN and NOTE), in words.
    channel_rename.py    Following a channel the server renames (IRCv3).
    account_registration.py  Registering the server's own way, and /verify (IRCv3).
    profiles.py          People's profiles, such as pronouns and status (IRCv3 metadata).
    known_certificates.py Servers' own certificates you accepted, remembered.
    ctcp.py              Answering CTCP requests, such as "which client are you using?"
    whois_info.py        A /whois answer gathered into one record, and read as lines.
    said_lines.py        How a chat line reads: who said it, notes such as "replying to you",
                         and their words (9.72).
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
    share_server.py      /sharelink and /addserver: sharing a server with a friend.
    links_support.py     Remembering links, copying and opening them, /links /copylink /openlink.
    links_dialog.py      The Links window.
    channel_list_dialog.py  The channel list window, F11 and /list.
    actions.py           Every action the program can do, said in words.
    actions_dialog.py    Control+K: finding an action by name, and doing it.
    network_choice.py    Choosing a network from the list, and a channel to start in.
    password_question.py Asking before your password is sent, when signing in without sending it
                         cannot be done (9.71).
    register_dialog.py   /register: registering your nickname with NickServ, or the server.
    whois_window.py      Control+I and /info: who someone is, in a window, with buttons;
                         and Control+F12 and /profile: someone's profile.
    notify_support.py    /notify and F4: changing the friends list, and who is on.
    reading_buffers.py   Alt+Home and End, and /buffer: moving between the six reading buffers.
    bot_settings.py      /bots: what counts as a bot, and what is done with bots and services.
    review_buffer.py     Keeping the messages for the reading buffers. Repeating and reviewing messages: Ctrl+1 to 9, Ctrl+arrow keys, Alt+Shift+Home and End, /position, /mark, /openthis, /readon.
    buffers_support.py   Separate windows for each server, channel and conversation.
    list_follow.py       The message list scrolling down as new messages come.
    window_size.py       Opening the window as big as you left it.
    program_icon.py      The program's icon, simple_irc.ico, on the window and the tray.
    list_keys.py         Enter and Tab in the main window's lists.
    people_support.py    The people list beside the messages, and its menu.
    alerts.py            Desktop notifications, the Windows tray and the Mac Dock.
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
    channel_voice.py     Control+Shift+F7 and /channelvoice: a system voice for one channel.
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
    song_links.py        the link Alt+comma, or /nowplaying link, sends for a song.
    until_clock.py       /until: how long until a time.
    todo_list.py         /todo: your own to-do list, kept between runs.
    unit_convert.py      /convert: units, with no internet.
    battery_volume.py    /battery, and /volume: the computer's own volume.
    slap.py              /slap: the large trout, or your own words.
    pc_flip_wifi.py      /pc, /pcuptime, /flip and /wifi.
    linux_system.py      Linux power details and whether Orca or Cthulhu is running.
    linux_accessibility.py  names of GTK controls for Orca and Cthulhu through AT-SPI.
    cthulhu_speech.py    native Cthulhu speech, interruption and braille over D-Bus.
    typing_box.py        the box you type in, keeping your place as you go to it.
    time_tools.py        the time every hour, /days, and /pomodoro.
    breathe.py           /breathe: a calm breathing guide.
    their_time.py        Alt+Shift+0 and /theirtime: what time it is for someone.
    birthdays.py         Control+Shift+Enter and /birthday: birthdays, said on the day.
    poll.py              Control+S and /poll: counting votes in a channel.
    network\claude_usage.py  Alt+Shift+F12, /claudeusage, answering !usage and !plainusage.
    countdown_moon_morse.py  /countdown, /moon and /morse.
    channel_notes.py     /channelnote: a note of your own for a channel.
    desktop.py           opening the program's folders: File Explorer, Finder, or xdg-open on Linux.
    drafts.py            half-typed text kept for each channel, if you choose.
    backup_support.py    /backup and /restore, and the Servers tab's buttons for them.
    formatting.py        Control+B and Control+G: bold and colours in what you type.
    channel_settings_window.py  Control+R: the channel settings window.
    spelling.py          Control+D: the misspelt words in the typing box, and suggestions.
    update_check.py      Once a day, whether a new version is out, where there is an
                         address to ask at (UPDATE_ADDRESS in app_info.py).
    mac_update.py        On macOS, putting a downloaded new version in place.
    linux_update.py      On Linux, running a downloaded new version's install.sh (9.56).
    linux_spelling.py    Spelling on Linux, with its Enchant library, reached through ctypes.
    linux_idle.py        Going away on Linux: how long unused, and locked, asked over D-Bus with GLib (9.53).
    linux_media.py       Now playing and /media on Linux, asking players over MPRIS (9.54).
    linux_volume_wifi.py /volume and /wifi on Linux: wpctl or pactl, and nmcli (9.55).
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
    secret.py            Locking saved passwords: Windows Data Protection, the Mac Keychain, or on Linux:
    linux_keyring.py     a key kept in the desktop's keyring, reached through libsecret with ctypes (9.52).
                         The locking is AES-GCM, by the cryptography package (9.69).
    networks.py          The list of well-known networks: the one place to update them.
    server_links.py      Writing and reading IRC links, such as ircs://irc.libera.chat:6697/#python.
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
