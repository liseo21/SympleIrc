"""The release check: start the real program the way main.py does, against a
pretend IRC server on this computer, then run every command and press every
shortcut through the window's own handlers, and check what reached the server,
the settings file and the chat logs.

    .venv\\Scripts\\python release_check.py

The window shows for a few seconds and closes by itself. Your own settings are
not touched: everything happens in a new folder that is deleted afterwards.
No keys are pressed on your computer, no web page opens, and no folder opens.
It says PASS or FAIL for each check, and exits with 1 if anything failed."""

import asyncio
import json
import logging
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
appdata = Path(tempfile.mkdtemp(prefix="simpleirc-release-"))
os.environ["USERPROFILE"] = str(appdata)  # received files (DCC) go under here, not your Downloads
scripts = appdata / "SimpleIRC" / "scripts"
scripts.mkdir(parents=True)
(scripts / "hi.mrc").write_text(
    "alias hi echo script alias works\nalias rawtest raw PING :fromscript\n", encoding="utf-8"
)
pack = appdata / "SimpleIRC" / "sounds" / "Test"  # a sound pack with one sound of its own
pack.mkdir(parents=True)
(pack / "mention.wav").write_bytes(b"RIFF")

# ---- the pretend IRC server ---------------------------------------------------

listener = socket.socket()
listener.bind(("127.0.0.1", 0))
listener.listen()
port = listener.getsockname()[1]
settings = {
    "servers": [{"name": "Local", "server": "127.0.0.1", "port": port, "nick": "Apple", "channels": "#test"}],
    "sounds": False,
    "show_times": True,
    "chat_logs": True,
    "chat_history": True,  # IRCv3: the pretend server keeps history...
    "echo_messages": True,  # ...and sends your messages back
}
(appdata / "SimpleIRC" / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
os.environ["APPDATA"] = str(appdata)
received: list[str] = []  # every line the program sent


def serve() -> None:
    while True:
        sock, _ = listener.accept()
        threading.Thread(target=client, args=(sock,), daemon=True).start()


OFFERED = b"server-time message-tags batch draft/chathistory echo-message away-notify multi-prefix"


def stamp() -> bytes:
    return b"@time=" + time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()).encode() + b" "


def client(sock: socket.socket) -> None:
    buffer = b""
    capped = user = False  # like a real server: no welcome until CAP END and USER
    while True:
        try:
            data = sock.recv(65536)
        except OSError:
            return
        if not data:
            return
        buffer += data
        while b"\r\n" in buffer:
            line, buffer = buffer.split(b"\r\n", 1)
            received.append(line.decode("utf-8", "replace"))
            if line == b"CAP LS 302":
                sock.sendall(b":srv CAP * LS :" + OFFERED + b"\r\n")
            elif line.startswith(b"CAP REQ :"):
                sock.sendall(b":srv CAP * ACK :" + line[len(b"CAP REQ :") :] + b"\r\n")
            elif line.startswith(b"CHATHISTORY LATEST #test"):
                sock.sendall(b":srv BATCH +h1 chathistory #test\r\n")
                sock.sendall(b"@batch=h1;time=2026-12-05T09:00:00.000Z :carol!u@h PRIVMSG #test :earlier\r\n")
                sock.sendall(b":srv BATCH -h1\r\n")
            elif line.startswith((b"PRIVMSG ", b"NOTICE ")):
                sock.sendall(stamp() + b":Apple!u@h " + line + b"\r\n")  # echo-message
            if line == b"CAP END" or line.startswith(b"USER"):
                capped, user = capped or line == b"CAP END", user or line.startswith(b"USER")
                if capped and user:
                    sock.sendall(b":srv 001 Apple :Welcome\r\n")
            elif line.startswith(b"JOIN"):
                channel = line.split()[1]
                sock.sendall(b":Apple!u@h JOIN " + channel + b"\r\n")
                sock.sendall(b":srv 353 Apple = " + channel + b" :Apple @bob +carol\r\n")
                sock.sendall(b":srv 366 Apple " + channel + b" :End\r\n")
                sock.sendall(b":bob!u@h PRIVMSG #test :see https://example.com apple\r\n")
            elif line.startswith(b"QUIT"):
                sock.close()
                return


threading.Thread(target=serve, daemon=True).start()

# ---- the real program, with nothing reaching outside this check --------------

sys.path.insert(0, str(PROJECT / "src"))
import wx  # noqa: E402

from simple_irc import __main__ as entry  # noqa: E402
from simple_irc.network import server_connection  # noqa: E402
from simple_irc.scripting.script_host import ScriptHost  # noqa: E402
from simple_irc.settings.key_bindings import FINISH  # noqa: E402
from simple_irc.ui import countdown_moon_morse, now_playing, sounds  # noqa: E402
from simple_irc.ui.main_window import MainFrame  # noqa: E402
from simple_irc.ui.typed_commands import COMMANDS  # noqa: E402


async def open_plain(host, port, certificate="", through=""):
    return await asyncio.open_connection(host, port)


server_connection.open_stream = open_plain  # the pretend server does not do TLS

# Your music and videos are never touched (fixed in release 4.20): this check presses
# every key, and Alt+Shift+K, PageDown and PageUp would really pause or skip what
# plays. Windows is never asked; what would have been asked is kept to check.
media_asked: list[str] = []


def refuse_media(script: str = "") -> str:
    media_asked.append(script)
    raise OSError("the release check never asks Windows about media")


def media_at_once(script, then) -> None:
    try:
        output, problem = now_playing.ask_windows(script), ""
    except OSError as error:
        output, problem = "", str(error)
    then(output, problem)


now_playing.ask_windows = refuse_media
now_playing.in_background = media_at_once
morse_beeps: list[tuple[int, int]] = []  # /morse beeps nothing aloud here (release 4.24)
countdown_moon_morse.beep = lambda hertz, ms: morse_beeps.append((hertz, ms))
server_connection.SEND_GAP = 0.05  # the flood guard, kept short so the check is quick
asked: list[tuple[str, str]] = []
ScriptHost.ask_raw = lambda self, script, line: asked.append((script, line)) or True  # the Yes/No box
opened: list[str] = []
os.startfile = lambda path: opened.append(str(path))  # pyright: ignore[reportAttributeAccessIssue]
webbrowser.open = lambda url, *args, **kwargs: opened.append(url) or True

errors: list[str] = []


class Catch(logging.Handler):
    def emit(self, record: logging.LogRecord) -> None:
        if record.levelno >= logging.ERROR:
            errors.append(self.format(record))


logging.getLogger().addHandler(Catch())
sys.excepthook = lambda *info: errors.append(repr(info[1]))

# Commands that open a window and wait for you are left out; the hidden window
# tests answer those. Everything else runs.
WAITS = {
    "/topics",  # release 4.27: a list, once the topic has changed
    "/exportsaved",
    "/links",
    "/people",
    "/find",
    "/settings",
    "/quit",
    "/list",
    "/readlog",
    "/actions",
    "/register",
    "/info",
    "/channelsettings",
    "/colour",
    "/backup",
    "/restore",
    "/missed",
    "/saved",  # Shift+F11, once something is saved (release 3.14)
    "/emoji",  # release 7.1: the list
}
TYPED = [
    "/help",
    "/soundvolume up",
    "/soundvolume 100",
    "/channelsound",
    "/spell teh",
    "/update",
    "/channelnoise next",
    "/channelnoise all",
    "/addline",
    "/ban bob",
    "/bouncer",
    "/bold",
    "/colour red",
    "/servers",
    "/server Local",
    "/copylink 1",
    "/openlink 1",
    "/scripts",
    "/timers",
    "/timers off",
    "/reload",
    "/unload hi",
    "/load hi",
    "/hi",
    "/channels",
    "/channel #test",
    "/join #other",
    "/part #other",
    "/nick Pear",
    "/nick Apple",
    "/msg bob hello",
    "/me waves",
    "/amsg back soon",
    "/channel #test",
    "/kick bob bye",
    "/topic",
    "/whois bob",
    "/names",
    "/speakown on",
    "/speakown off",
    "/ignore eve",
    "/ignore",
    "/unignore eve",
    "/speak",
    "/speak off",
    "/speak next",
    "/speak toggle",
    "/speak toggle",
    "/speak all",
    "/find SEE HTTPS",
    "/findnext",
    "/findprevious",
    "/when",
    "/unread",
    "/jump",
    "/logs",
    "/scriptsfolder",
    "/rawtest",
    "/scriptraw",
    "/repeat 1",
    "/repeat mention",
    "/speech off",
    "/speech on",
    "/keys",
    "/keys F1",
    "/fingerprint",
    "/windows",
    "/soundpack",
    "/soundpack next",
    "/sound",
    "/sound join",
    "/sound join next",
    "/sound leave off",
    "/soundsfolder",
    "/caps",
    "/forgetcertificate",
    "/servercertificate",
    "/reply",
    "/reply off",
    "/react",
    "/deletemessage",
    "/thread",
    "/unreact",
    "/saved",  # before anything is saved, so it says so instead of opening its window
    "/savemessage",
    "/profile bob",  # releases 3.15 to 3.18: each says it is off
    "/myprofile",
    "/setname Lisa",
    "/verify 123456",
    "/sayas",  # releases 3.22 to 3.24
    "/autofix teh = the",  # release 8.1
    "/autofix",
    "/remind 1h the release check",
    "/later 1h hello",
    "/remind at 23:59 the clock",
    "/remind every 2h stretch",
    "/reminders",
    "/reminders cancel all",
    "/channelwords",
    "/tell bob see you",
    "/tell",
    "/tell cancel all",
    "/channelvoice",
    "/channelvoice off",
    "/answer",
    "/answer hello",
    "/peek #test",
    "/peek bob 5",
    "/phrase add hi = hello everyone",
    "/phrase",
    "/phrase 1",
    "/phrase remove 1",
    "/quiethours 22:00 7:00",
    "/quiethours",
    "/quiethours off",
    "/hush bob",
    "/hush",
    "/unhush bob",
    "/speakwords 40",
    "/speakwords",
    "/speakwords off",
    "/personsound bob join",
    "/personsound",
    "/personsound bob off",
    "/last bob",
    "/lastgo bob",
    "/seen bob",
    "/stats",
    "/snooze 30m",
    "/snooze",
    "/snooze off",
    "/length",
    "/fix teh the",
    "/fix the",
    "/active",
    "/active 1h",
    "/cite",
    "/where",
    "/oldtopic",
    "/pin",
    "/pinned",
    "/pinned next",
    "/unpin",
    "/lag",
    "/calc 12*7+3",
    "/calc send 2^10",
    "/roll",
    "/roll 2d6+1",
    "/pick pizza, pasta or salad",
    "/typing",
    "/faster",
    "/slower",
    "/catchup",
    "/snoozeall 30m",
    "/snoozeall",
    "/snoozeall off",
    "/from bob",
    "/copylast",
    "/copylast 3",
    "/letters bob_99",
    "/ignore zed 1h",
    "/ignore",
    "/unignore zed",
    "/joined",
    "/joined 1h",
    "/busiest",
    "/busiest 1h",
    "/whoami",
    "/nicks bob",
    "/mentioned",
    "/namelast",
    "/shareclient",
    "/whatsnew",
    "/takeback",
    "/sendwait",
    "/sendwait 3",
    "/emoji tada",
    "/keyhelp",
    "/keyhelp",
    "/awaylist",
    "/uptime",
    "/readall",
    "/back",
    "/topicwho",
    "/count hello",
    "/stopwatch",
    "/stopwatch stop",
    "/clock",
    "/ops",
    "/rejoin",
    "/random",
    "/soundsoff",
    "/soundsoff",
    "/topwords",
    "/closeall",
    "/clear",
    "/waitfor nobodyhere",
    "/waitfor stop",
    "/created",
    "/whosaid hello",
    "/sayagain",
    "/lastprivate",
    "/quietest",
    "/nowplaying wrong",
    "/np me",
    "/nowplaying words",
    "/media",
    "/songs",
    "/until 17:00",
    "/until",
    "/todo check the release",
    "/todo",
    "/todo done 1",
    "/media sleep",
    "/convert 5 km to miles",
    "/battery",
    "/volume",
    "/slap bob",
    "/pc",
    "/flip",
    "/flip send",
    "/wifi",
    "/days 25 dec",
    "/days",
    "/pomodoro start",
    "/pomodoro",
    "/pomodoro stop",
    "/breathe",
    "/breathe stop",
    "/countdown 3",
    "/countdown stop",
    "/moon",
    "/morse sos",
    "/morse stop",
    "/follow",
    "/follow next",
    "/oldest",
    "/newest",
    "/mentionback",
    "/mentionnext",
    "/friendback",
    "/friendnext",
    "/sincemine",
    "/tenback",
    "/tennext",
    "/firstback",
    "/firstnext",
    "/mineback",
    "/minenext",
    "/actionback",
    "/actionnext",
    "/longback",
    "/longnext",
    "/gapback",
    "/gapnext",
    "/toback",
    "/tonext",
    "/jointhis",
    "/usethis",
    "/namethis",
    "/answered",
    "/answeredby",
    "/askedback",
    "/askednext",
    "/unanswered",
    "/talkers",
    "/opback",
    "/opnext",
    "/linkback",
    "/linknext",
    "/questionback",
    "/questionnext",
    "/speakerback",
    "/speakernext",
    "/position",
    "/mark",
    "/gomark",
    "/answerthis",
    "/copythis",
    "/openthis",
    "/linkthis",
    "/myquestion",
    "/betweenback",
    "/betweennext",
    "/aboutthis",
    "/privatethis",
    "/forwardthis bob",
    "/readon",
    "/ago 10m",
    "/return",
    "/gothere",
    "/awayfor 1h checking",
    "/away",
    "/hidewords spoiler",
    "/hidewords",
    "/hidewords off",
    "/channelnote remember this",
    "/channelnote",
    "/channelnote off",
    "/personnote bob met at the meetup",
    "/personnote bob",
    "/personnote",
    "/personnote here",
    "/personnote bob off",
    "/notethis",
    "/personvoice list",
    "/personvoice bob 1",
    "/personvoice bob speed 70",
    "/personvoice bob",
    "/personvoice",
    "/personvoice bob off",
    "/history 10",
    "/dcc",
    "/downloads",
    "/notify add bob",
    "/notify",
    "/notify remove bob",
    "/nosuchcommand",
]
covered = {command.split()[0][1:] for command in TYPED} | {w[1:] for w in WAITS}
missing = (
    set(COMMANDS)
    - covered
    - {"nextserver", "previousserver", "window", "bind", "unbind", "connect", "disconnect"}
)
assert not missing, f"the release check does not run {missing}"

results: list[tuple[str, bool, str]] = []


def check(name: str, passed: bool, detail: object = "") -> None:
    results.append((name, passed, str(detail)))


def texts(frame: MainFrame) -> list[str]:
    return [frame.messages.GetString(i) for i in range(frame.messages.GetCount())]


def press(frame: MainFrame, item_id: int) -> None:
    frame.ProcessEvent(wx.CommandEvent(wx.wxEVT_MENU, item_id))


def drive(frame: MainFrame) -> None:
    conn = frame.servers.active
    if conn is None or conn.channel != "#test" or not frame.links.records:
        wx.CallLater(50, drive, frame)
        return
    check("connected and joined #test", True)
    start = frame.messages.GetCount()
    for command in TYPED:
        frame.commands.handle(command)
    # Sound packs: what the typed commands chose, before F6 to F8 change it again.
    s = frame.settings
    check(
        "/soundpack and /sound chose the pack and the join and leave sounds",
        (s.sound_pack, s.event_sounds) == ("Test", (("join", "standard"), ("leave", "off"))),
        (s.sound_pack, s.event_sounds),
    )
    mention = sounds.choose("mention", s.sound_pack, s.event_sounds, frame.sound_files)
    leave = sounds.choose("leave", s.sound_pack, s.event_sounds, frame.sound_files)
    check(
        "the pack's own sound is used, and an event switched off plays nothing",
        mention == pack / "mention.wav" and leave is None,
        (mention, leave),
    )
    frame.input_box.SetValue("plain chat line")
    frame.commands.on_enter(None)  # pyright: ignore[reportArgumentType]

    # Every shortcut, through the window's own handlers.
    box = frame.input_box
    shortcuts = frame.shortcuts
    fired, finish_wrong = 0, []
    for item_id, command in list(shortcuts.commands.items()):
        if command in WAITS:
            continue
        box.SetValue("bob")
        press(frame, item_id)
        fired += 1
        if command.endswith(FINISH):
            expected = command[: -len(FINISH)] + " bob"
            if box.GetValue() != expected:
                finish_wrong.append((command, box.GetValue()))
    box.SetValue("")
    waits = sum(1 for c in shortcuts.commands.values() if c in WAITS)
    check(f"every shortcut ran ({fired}, and {waits} that open windows left out)", fired >= 50, fired)
    check("keys that need more put the command in the typing box", not finish_wrong, finish_wrong)
    check(
        "the media keys ran, but nothing reached your music or videos",
        any("TryTogglePlayPauseAsync" in s for s in media_asked),
        len(media_asked),
    )

    # Your own keys.
    frame.commands.handle("/bind Control+Shift+H /msg nickserv ...")
    frame.commands.handle("/bind Control+C /help")  # refused: typing needs it
    frame.commands.handle("/unbind F1")
    keys = shortcuts.keys
    h = [i for i, k in keys.items() if k == "Ctrl+Shift+H"]
    if h:
        press(frame, h[0])
    check("/bind made a working key", box.GetValue() == "/msg nickserv ", box.GetValue())
    check("/bind refused Control+C", "Ctrl+C" not in keys.values())
    check("/unbind removed F1", "F1" not in keys.values())
    box.SetValue("")
    wx.CallLater(800, finish, frame, start)


EXPECTED = (
    "JOIN #other",
    "PART #other",
    "NICK Pear",
    "PRIVMSG bob :hello",
    "PRIVMSG #test :plain chat line",
    "KICK #test bob :bye",
    "PING :fromscript",
    "TOPIC #test",
    "WHOIS bob",
)
WAIT_TRIES = 40  # a quarter of a second each: the program spaces out what it sends


def finish(frame: MainFrame, start: int, tries: int = 0) -> None:
    arrived = all(line in set(received) for line in EXPECTED)
    # Your own message comes back from the server a moment after it gets it: wait for that too.
    echoed_back = any(t.endswith("You: plain chat line") for t in texts(frame)[start:])
    if tries < WAIT_TRIES and not (arrived and echoed_back):
        wx.CallLater(250, finish, frame, start, tries + 1)  # not all there yet: wait, not fail
        return
    shown = texts(frame)[start:]
    unknown = [t for t in shown if "Unknown command" in t]
    check("only /nosuchcommand was unknown", len(unknown) == 1, unknown)
    check("a script alias ran", any(t.endswith("script alias works") for t in shown))
    check("the script asked before its raw line", asked == [("hi.mrc", "PING :fromscript")], asked)
    sent = set(received)
    for line in EXPECTED:
        check(f"the server got {line}", line in sent)
    check("nothing sent carried a NUL", not any("\0" in r for r in received))
    check(
        "IRCv3: asked what the server can do, took what it uses, then CAP END",
        "CAP LS 302" in sent and "CAP END" in sent and any("draft/chathistory" in r for r in received),
    )
    check(
        "IRCv3: history asked for on joining #test",
        any(r.startswith("CHATHISTORY LATEST #test") for r in received),
    )
    check(
        "IRCv3: history shown, and said",
        any(t.endswith("1 earlier message from the history of #test.") for t in shown),
    )
    echoed = [t for t in shown if t.endswith("You: plain chat line")]
    check("IRCv3: your message shown once, as the server sent it back", len(echoed) == 1, echoed)
    check("no web page or folder really opened", all(isinstance(o, str) for o in opened), opened)
    frame.Close()


original_init = MainFrame.__init__


def init_and_drive(self, *args, **kwargs):
    original_init(self, *args, **kwargs)
    wx.CallLater(100, drive, self)
    wx.CallLater(40000, self.Close)  # in case something hangs


MainFrame.__init__ = init_and_drive
try:
    entry.main()  # the real start-up: logging, app, window, main loop
    check("QUIT sent on closing", any(r.startswith("QUIT") for r in received))
    saved = json.loads((appdata / "SimpleIRC" / "settings.json").read_text(encoding="utf-8"))
    check(
        "your keys reached the settings file",
        saved.get("key_bindings") == [["Ctrl+Shift+H", "/msg nickserv ..."], ["F1", ""]],
        saved.get("key_bindings"),
    )
    logs = list((appdata / "SimpleIRC" / "logs").rglob("#test *.txt"))
    check(
        "a chat log was written for #test",
        bool(logs) and "plain chat line" in logs[0].read_text(encoding="utf-8"),
    )
    log = appdata / "SimpleIRC" / "connection.log"
    check(
        "the connection log has no chat in it",
        log.exists() and "plain chat line" not in log.read_text("utf-8"),
    )
    check("nothing raised or logged an error", not errors, errors)
finally:
    logging.shutdown()
    shutil.rmtree(appdata, ignore_errors=True)

for name, passed, detail in results:
    print(("PASS  " if passed else "FAIL  ") + name + ("" if passed or not detail else f": {detail}"))
failed = [name for name, passed, _ in results if not passed]
print(f"\n{len(results) - len(failed)} of {len(results)} checks passed." + (" FAILED." if failed else ""))
sys.exit(1 if failed else 0)
