# Plan: what comes after version 1.3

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

Once in about 64 full test runs, the tests crashed. The tests now record where a crash happens. While working on the versions above, I run the whole test suite 200 times in the background now and then. If it crashes again, the record names the test and line, and I fix it before the version it turned up in is committed.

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
