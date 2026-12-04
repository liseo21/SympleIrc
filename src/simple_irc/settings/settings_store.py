"""Your settings: where they are kept, the defaults, and loading and saving them.
Also the list of servers, and the connection log, which records what happened
on the network."""

import json
import os
import time
import uuid

from simple_irc.protocol.irc_protocol import parse_channels

# One server you can connect to. Your settings hold a list of these.
DEFAULT_PROFILE = {
    "name": "Libera",             # what it is called when you hear it, and in /server
    "server": "irc.libera.chat",  # the address
    "port": 6697,
    "nick": "Apple",
    "channels": "##apple-test",   # channels to join, separated by commas
    "autoconnect": True,          # connect when the program starts
    "account": "",                # login name for signing in (blank means use the nickname)
    "password": "",               # password for signing in (blank means do not sign in)
}

DEFAULT_SETTINGS = {
    "servers": [],               # the list of servers. load_settings fills this in
    "always_label": False,       # label every message with its channel
    "sounds": True,              # play a short sound for messages, joins and so on
    "quiet_mode": False,         # speak only mentions, private messages and important notices
    "scripts": True,             # run mIRC-style extension scripts from the scripts folder
    "review_buffer": True,       # Ctrl+Up and Ctrl+Down step through everything printed
    "chat_arrows": True,         # Ctrl+Left and Ctrl+Right step through chat only
    "repeat_shortcuts": True,    # Ctrl+1 to 9 and Ctrl+0
}

LEGACY_KEYS = ("server", "port", "nick", "channels")  # from when there was only one server


def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "SimpleIRC", "settings.json")


def new_profile_id():
    return uuid.uuid4().hex[:8]


def default_name(server):
    """irc.libera.chat becomes Libera."""
    parts = [p for p in server.split(".") if p]
    base = parts[-2] if len(parts) >= 2 else (parts[0] if parts else "Server")
    return base.capitalize()


def validate_profile(fields, other_names):
    """Check what was typed for one server.
    Returns (profile, None, None) if it is fine, or (None, message, field) if not.
    field says which box to put the cursor in."""
    name = str(fields.get("name", "")).strip()
    if not name:
        return None, "Enter a name for this server, for example Libera.", "name"
    if name.lower() in [n.lower() for n in other_names]:
        return None, "Another server already has that name. Choose a different one.", "name"
    server = str(fields.get("server", "")).strip()
    if not server or " " in server:
        return None, "Enter a server address, for example irc.libera.chat.", "server"
    try:
        port = int(str(fields.get("port", "")).strip())
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        return None, "The port must be a number from 1 to 65535. Libera.Chat uses 6697.", "port"
    nick = str(fields.get("nick", "")).strip()
    if not nick or " " in nick:
        return None, "Enter a nickname with no spaces.", "nick"
    account = str(fields.get("account", "")).strip()
    if any(c.isspace() or c == "\0" for c in account):
        return None, "The login name cannot contain spaces.", "account"
    password = str(fields.get("password", ""))
    if any(c in password for c in "\r\n\0"):
        return None, "The password cannot contain line breaks.", "password"
    profile = {
        "name": name,
        "server": server,
        "port": port,
        "nick": nick,
        "channels": ", ".join(parse_channels(str(fields.get("channels", "")))),
        "autoconnect": bool(fields.get("autoconnect", True)),
        "account": account,
        "password": password,
    }
    return profile, None, None


def clean_profile(raw, taken_names, taken_ids):
    """Tidy one server read from the settings file. Returns None if it is unusable."""
    if not isinstance(raw, dict):
        return None

    def pick(key):
        default = DEFAULT_PROFILE[key]
        value = raw.get(key, default)
        return value if type(value) is type(default) else default

    server = pick("server").strip()
    if not server or " " in server:
        return None
    port = pick("port")
    if not 1 <= port <= 65535:
        port = DEFAULT_PROFILE["port"]
    nick = pick("nick").strip()
    if not nick or " " in nick:
        nick = DEFAULT_PROFILE["nick"]
    # A missing name is worked out from the address, not taken from the default server.
    given = raw.get("name")
    base = (given.strip() if isinstance(given, str) else "") or default_name(server)
    name, number = base, 2
    while name.lower() in taken_names:
        name = "%s %d" % (base, number)
        number += 1
    ident = raw.get("id")
    if not isinstance(ident, str) or not ident or ident in taken_ids:
        ident = new_profile_id()
        while ident in taken_ids:
            ident = new_profile_id()
    return {
        "id": ident,
        "name": name,
        "server": server,
        "port": port,
        "nick": nick,
        "channels": ", ".join(parse_channels(pick("channels"))),
        "autoconnect": pick("autoconnect"),
        "account": pick("account").strip(),
        "password": pick("password"),
    }


def load_settings():
    """Read saved settings. Anything missing or broken falls back to the default.
    Settings saved by older versions, which had a single server, are carried over."""
    settings = dict(DEFAULT_SETTINGS)
    data = {}
    try:
        with open(settings_path(), "r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if isinstance(loaded, dict):
            data = loaded
    except Exception:
        pass
    for key, default in DEFAULT_SETTINGS.items():
        if key != "servers" and key in data and type(data[key]) is type(default):
            settings[key] = data[key]

    if isinstance(data.get("servers"), list):
        raw_servers = data["servers"]
    elif any(key in data for key in LEGACY_KEYS):
        raw_servers = [{key: data[key] for key in LEGACY_KEYS if key in data}]
    else:
        raw_servers = [dict(DEFAULT_PROFILE)]  # the first time the program runs

    servers, names, ids = [], set(), set()
    for raw in raw_servers:
        profile = clean_profile(raw, names, ids)
        if profile:
            servers.append(profile)
            names.add(profile["name"].lower())
            ids.add(profile["id"])
    settings["servers"] = servers
    return settings


def save_settings(settings):
    """Save settings. Returns True if it worked."""
    try:
        path = settings_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(settings, handle, indent=2)
        return True
    except OSError:
        return False


def log_event(text):
    """Add a line to connection.log, so we can see exactly what happened."""
    try:
        path = os.path.join(os.path.dirname(settings_path()), "connection.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path) and os.path.getsize(path) > 200000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except OSError:
        pass
