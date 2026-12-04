"""Managing several servers: the list of connections, which one you are typing
to, switching between them, and the /servers, /server, /connect and
/disconnect commands."""

from __future__ import annotations

from typing import TYPE_CHECKING

from simple_irc.network.server_connection import ServerConnection

if TYPE_CHECKING:
    from simple_irc.settings.settings_store import Settings


class ServersMixin:
    """The main window's side of having more than one server."""

    def setup_connections(self) -> None:
        """Make a connection for every saved server, and start the ones that connect at startup."""
        self.connections = [ServerConnection(self, p) for p in self.settings.servers]
        self.active = self.connections[0] if self.connections else None
        if not self.connections:
            self.add_message("No servers are set up. Press Control+comma to add one.", speak=True)
            return
        starting = [c for c in self.connections if c.profile.autoconnect]
        if not starting:
            self.add_message("No server connects at startup. Type /connect to connect one.", speak=True)
        for conn in starting:
            conn.start()

    def shutdown_connections(self) -> None:
        for conn in self.connections:
            conn.stop()

    def connection_named(self, name: str | None) -> ServerConnection | None:
        for conn in self.connections:
            if conn.name == name:
                return conn
        return None

    def find_connection(self, wanted: str) -> tuple[ServerConnection, None] | tuple[None, str]:
        """Find a server by what you typed. Returns (connection, None) or (None, message)."""
        wanted = wanted.strip().lower()
        exact = [c for c in self.connections if c.name.lower() == wanted]
        if exact:
            return exact[0], None
        partial = [c for c in self.connections if c.name.lower().startswith(wanted)]
        if len(partial) == 1:
            return partial[0], None
        if len(partial) > 1:
            return None, "That matches more than one server: " + ", ".join(c.name for c in partial) + "."
        names = ", ".join(c.name for c in self.connections) or "none"
        return None, "No server called " + wanted + ". Your servers are: " + names + "."

    # ---- switching ----------------------------------------------------

    def announce_active(self) -> None:
        conn = self.active
        if conn is None:
            self.add_message("No server is set up.", speak=True)
            return
        self.add_message(f"Now on {conn.name}, {conn.status_text()}.", speak=True)

    def set_active(self, conn: ServerConnection) -> None:
        self.active = conn
        self.announce_active()

    def switch_server(self, step: int) -> None:
        """Control+Page Down goes to the next server, Control+Page Up to the one before."""
        if not self.connections:
            self.add_message("No server is set up.", speak=True)
            return
        if len(self.connections) < 2:
            self.add_message("There is only one server.", speak=True)
            return
        index = self.connections.index(self.active) if self.active in self.connections else 0
        self.set_active(self.connections[(index + step) % len(self.connections)])

    # ---- commands --------------------------------------------------------

    def server_command(self, command: str, argument: str) -> None:
        if command == "servers":
            if not self.connections:
                self.add_message("No servers are set up. Press Control+comma to add one.", speak=True)
                return
            parts = []
            for conn in self.connections:
                mark = " (you are typing to this one)" if conn is self.active else ""
                parts.append(f"{conn.name}, {conn.status_text()}{mark}")
            self.add_message(
                f"{len(parts)} server{'' if len(parts) == 1 else 's'}. {'. '.join(parts)}.",
                speak=True,
            )
            return

        if command == "server":
            if not argument:
                self.announce_active()
                return
            conn, problem = self.find_connection(argument)
            if conn is None:
                self.add_message(problem, speak=True)
            else:
                self.set_active(conn)
            return

        # connect and disconnect: a name, or the server you are on
        if argument:
            conn, problem = self.find_connection(argument)
            if conn is None:
                self.add_message(problem, speak=True)
                return
        else:
            conn = self.active
            if conn is None:
                self.add_message("No server is set up.", speak=True)
                return
        if command == "connect":
            self.connect_server(conn)
        else:
            self.disconnect_server(conn)

    def connect_server(self, conn: ServerConnection) -> None:
        if conn.running:
            self.add_message(f"{conn.name} is already connected or connecting.", speak=True)
            return
        # A fresh connection object, so nothing is left over from the last time.
        fresh = ServerConnection(self, conn.profile)
        self.connections[self.connections.index(conn)] = fresh
        if self.active is conn:
            self.active = fresh
        fresh.start()

    def disconnect_server(self, conn: ServerConnection) -> None:
        if not conn.running:
            self.add_message(f"{conn.name} is not connected.", speak=True)
            return
        conn.stop()
        self.add_message(f"Disconnected from {conn.name}.", speak=True, sound="disconnect")

    # ---- settings changes --------------------------------------------------

    def apply_server_changes(self, old_settings: Settings) -> None:
        """Make changes to the list of servers take effect now.
        self.settings already holds the new settings."""
        old_by_id = {p.id: p for p in old_settings.servers}
        existing = {c.profile.id: c for c in self.connections}
        new_profiles = self.settings.servers
        new_ids = [p.id for p in new_profiles]

        for ident, conn in existing.items():
            if ident not in new_ids:
                conn.stop()
                self.add_message("Removed server " + conn.name + ".", speak=True)

        ordered, added, changed = [], [], []
        for profile in new_profiles:
            conn = existing.get(profile.id)
            if conn is None:
                conn = ServerConnection(self, profile)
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
            self.add_message("Added server " + conn.name + ".", speak=True)
            if conn.profile.autoconnect:
                conn.start()

        if self.active not in self.connections:
            self.active = self.connections[0] if self.connections else None
            self.announce_active()
