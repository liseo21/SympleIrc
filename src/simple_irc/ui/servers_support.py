"""Managing several servers: the list of connections, which one you are typing
to, switching between them, and the /servers, /server, /connect and
/disconnect commands."""

from __future__ import annotations

import concurrent.futures
from typing import TYPE_CHECKING

from simple_irc.network.server_connection import GOODBYE_WAIT, ServerConnection
from simple_irc.ui import start_place

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import Settings
    from simple_irc.ui.main_window import MainFrame

# Longest the program waits for servers to say goodbye when it closes.
SHUTDOWN_WAIT = GOODBYE_WAIT + 1


class ServerList:
    """The main window's servers, and the one you are typing to."""

    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.connections: list[ServerConnection] = []  # one for each server, in settings order
        self.active: ServerConnection | None = None  # the server your typing goes to

    def say(self, text: str, sound: str | None = None) -> None:
        self.frame.add_message(text, speak=True, sound=sound)

    def setup(self) -> None:
        """Make a connection for every saved server, and start the ones that connect at startup."""
        self.connections = [ServerConnection(self.frame, p) for p in self.frame.settings.servers]
        self.active = self.connections[0] if self.connections else None
        start_place.choose(self.frame)  # where you left off, if you chose that (release 8.5)
        if not self.connections:
            self.say("No servers are set up. Press Control+comma to add one.")
            return
        starting = [c for c in self.connections if c.profile.autoconnect]
        if not starting:
            self.say("No server connects at startup. Type /connect to connect one.")
        for conn in starting:
            conn.start()

    def shutdown(self) -> None:
        """Disconnect every server, waiting a moment so each one can say goodbye."""
        tasks = [task for task in (conn.stop() for conn in self.connections) if task is not None]
        concurrent.futures.wait(tasks, timeout=SHUTDOWN_WAIT)

    def named(self, name: str | None) -> ServerConnection | None:
        for conn in self.connections:
            if conn.name == name:
                return conn
        return None

    def find(self, wanted: str) -> tuple[ServerConnection | None, str]:
        """Find a server by what you typed. Returns (connection, "") or (None, why not)."""
        wanted = wanted.strip().lower()
        exact = [c for c in self.connections if c.name.lower() == wanted]
        if exact:
            return exact[0], ""
        partial = [c for c in self.connections if c.name.lower().startswith(wanted)]
        if len(partial) == 1:
            return partial[0], ""
        if len(partial) > 1:
            return None, "That matches more than one server: " + ", ".join(c.name for c in partial) + "."
        names = ", ".join(c.name for c in self.connections) or "none"
        return None, "No server called " + wanted + ". Your servers are: " + names + "."

    # ---- switching ----------------------------------------------------

    def announce_active(self) -> None:
        conn = self.active
        if conn is None:
            self.say("No server is set up.")
            return
        self.say(f"Now on {conn.name}, {conn.status_text()}.")

    def set_active(self, conn: ServerConnection) -> None:
        self.active = conn
        if conn.channel:
            conn.switch_to(conn.channel)  # you are looking there now, so its messages are read
        self.announce_active()

    def switch(self, step: int) -> None:
        """Control+Page Down goes to the next server, Control+Page Up to the one before."""
        if not self.connections:
            self.say("No server is set up.")
            return
        if len(self.connections) < 2:
            self.say("There is only one server.")
            return
        index = self.connections.index(self.active) if self.active in self.connections else 0
        self.set_active(self.connections[(index + step) % len(self.connections)])

    # ---- commands --------------------------------------------------------

    def command(self, command: str, argument: str) -> None:
        """/servers, /server [name], /connect [name] and /disconnect [name]."""
        if command == "servers":
            self.list_servers()
            return

        if command == "server":
            if not argument:
                self.announce_active()
                return
            conn, problem = self.find(argument)
            if conn is None:
                self.say(problem)
            else:
                self.set_active(conn)
            return

        # connect and disconnect: a name, or the server you are on
        if argument:
            conn, problem = self.find(argument)
            if conn is None:
                self.say(problem)
                return
        else:
            conn = self.active
            if conn is None:
                self.say("No server is set up.")
                return
        if command == "connect":
            self.connect(conn)
        else:
            self.disconnect(conn)

    def list_servers(self) -> None:
        if not self.connections:
            self.say("No servers are set up. Press Control+comma to add one.")
            return
        parts = []
        for conn in self.connections:
            mark = " (you are typing to this one)" if conn is self.active else ""
            parts.append(f"{conn.name}, {conn.status_text()}{mark}")
        self.say(f"{len(parts)} server{'' if len(parts) == 1 else 's'}. {'. '.join(parts)}.")

    def connect(self, conn: ServerConnection) -> None:
        if conn.running:
            self.say(f"{conn.name} is already connected or connecting.")
            return
        # A fresh connection object, so nothing is left over from the last time.
        fresh = ServerConnection(self.frame, conn.profile)
        self.connections[self.connections.index(conn)] = fresh
        if self.active is conn:
            self.active = fresh
        fresh.start()

    def disconnect(self, conn: ServerConnection) -> None:
        if not conn.running:
            self.say(f"{conn.name} is not connected.")
            return
        conn.stop()
        self.say(f"Disconnected from {conn.name}.", sound="disconnect")

    # ---- settings changes --------------------------------------------------

    def apply_changes(self, old_settings: Settings) -> None:
        """Make changes to the list of servers take effect now.
        The window's settings already hold the new settings."""
        old_by_id = {p.id: p for p in old_settings.servers}
        existing = {c.profile.id: c for c in self.connections}
        new_profiles = self.frame.settings.servers
        new_ids = [p.id for p in new_profiles]

        for ident, conn in existing.items():
            if ident not in new_ids:
                conn.stop()
                self.say("Removed server " + conn.name + ".")

        ordered: list[ServerConnection] = []
        added: list[ServerConnection] = []
        changed = []
        for profile in new_profiles:
            conn = existing.get(profile.id)
            if conn is None:
                conn = ServerConnection(self.frame, profile)
                added.append(conn)
            else:
                old_profile = old_by_id.get(profile.id, conn.profile)
                if old_profile != profile:
                    changed.append((conn, old_profile))
                conn.profile = profile
            ordered.append(conn)
        self.connections = ordered  # set before starting, so new messages are labelled correctly

        for conn, old_profile in changed:
            if conn.running:
                conn.apply_connection_changes(old_profile)
        for conn in added:
            self.say("Added server " + conn.name + ".")
            if conn.profile.autoconnect:
                conn.start()

        if self.active not in self.connections:
            self.active = self.connections[0] if self.connections else None
            self.announce_active()
