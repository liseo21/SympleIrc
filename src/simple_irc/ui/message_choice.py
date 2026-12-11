"""Choosing a message to reply to, react to or delete (releases 3.5 to 3.7).

The message is the line you are on in the message list (Alt+M), if you are
there and it is a message the server gave an ID. Otherwise, from the typing
box, it is the newest message where you are typing: from someone else to reply
or react to, or your own to delete.

/reply (F2) with nothing after it says which message you are replying to, and
the next thing you send replies to it; /reply off forgets it. /reply and text
replies at once. /react (Shift+F2) offers a list of reactions, and /react and a
reaction sends it. /deletemessage (Control+Shift+Delete) deletes your message,
after asking. The Applications key in the message list gives a menu of these.

/thread (Control+F2, release 3.10) shows the message's conversation: it and
every reply to it, in a window, to read in order and reply from. Sending a
reaction you already gave takes it back (release 3.11), as does /unreact.
The menu also saves the message (saved_window.py, release 3.14).

Each needs its box ticked on the Window tab of settings (message_actions.py
says what each does on the server)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import wx

from simple_irc.network.message_refs import MessageRef
from simple_irc.ui import emoji_support
from simple_irc.ui.thread_window import ThreadDialog

if TYPE_CHECKING:
    from simple_irc.network.server_connection import ServerConnection
    from simple_irc.ui.main_window import MainFrame

# The reactions /react offers, each with its name first so it is read well.
REACTIONS = (
    ("thumbs up", "👍"),
    ("heart", "❤️"),
    ("laughing", "😂"),
    ("party", "🎉"),
    ("surprised", "😮"),
    ("sad", "😢"),
    ("eyes", "👀"),
    ("done", "✅"),
    ("thank you", "🙏"),
)
OTHER_EMOJI = "Other emoji, from the emoji list"
OFF = {"replies": "Replies are off", "reactions": "Reactions are off", "deleting": "Deleting messages is off"}
SETTINGS = {
    "replies": "Show which message a message replies to, and let me reply to one",
    "reactions": "Show reactions to messages, and let me react to one",
    "deleting": "Let me delete my messages, and say when someone deletes one",
}
MENU = (
    ("replies", "&Reply to this message\tF2", "/reply"),
    ("replies", "Show the &conversation\tCtrl+F2", "/thread"),
    ("reactions", "Re&act to this message...\tShift+F2", "/react"),
    ("deleting", "&Delete my message...\tCtrl+Shift+Delete", "/deletemessage"),
    ("saving", "&Save this message\tCtrl+F11", "/savemessage"),  # always there (release 3.14)
)


class MessageChoice:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame
        self.replying: MessageRef | None = None  # what the next message you send replies to
        self.menu_line: int | None = None  # the line the message list's menu is for, while it is open

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def switched_on(self, feature: str) -> bool:
        settings = self.frame.settings
        return {
            "replies": settings.replies,
            "reactions": settings.reactions,
            "deleting": settings.redaction,
            "saving": True,
        }[feature]

    # ---- which message ----------------------------------------------------------

    def chosen(self, own: bool) -> MessageRef | None:
        """The line you are on in the message list, if you are there and it has an ID;
        otherwise the newest message where you are typing, yours if own, else someone else's."""
        frame = self.frame
        listbox = frame.messages
        index = listbox.GetSelection() if self.menu_line is None else self.menu_line
        if self.menu_line is not None or wx.Window.FindFocus() is listbox:
            if index == wx.NOT_FOUND or index >= len(frame.line_refs):
                return None
            return frame.line_refs[index]
        conn = frame.servers.active
        if conn is None or not conn.channel:
            return None
        server = conn.profile.id
        for ref in reversed(frame.line_refs):
            if ref is not None and ref.own == own and ref.same_place(server, conn.channel):
                return ref
        return None

    def ready(self, feature: str, own: bool = False) -> tuple[ServerConnection, MessageRef] | None:
        """The server and message to act on, or None, having said why not."""
        if not self.switched_on(feature):
            self.say(f'{OFF[feature]}. Tick "{SETTINGS[feature]}" on the Window tab of settings.')
            return None
        ref = self.chosen(own)
        if ref is None:
            which = "of yours " if own else ""
            self.say(
                f"No message {which}to choose here. Go to one in the message list, Alt+M, "
                "on a server that gives messages IDs."
            )
            return None
        conn = self.frame.buffers.connection(ref.server)
        problem = conn.message_actions.problem(feature) if conn else "That server is not set up any more."
        if conn is None or problem:
            self.say(problem)
            return None
        return conn, ref

    # ---- replies (release 3.5) ---------------------------------------------------

    def reply(self, argument: str) -> None:
        """/reply [text], or /reply off."""
        if argument.lower() == "off":
            if self.replying is None:
                self.say("You are not replying to a message.")
            else:
                self.replying = None
                self.say("No longer replying. What you send next is an ordinary message.")
            return
        found = self.ready("replies")
        if found is not None:
            self.reply_to(*found, argument)

    def reply_to(self, conn: ServerConnection, ref: MessageRef, argument: str = "") -> None:
        """Reply to ref: with argument, at once; otherwise with the next message you send."""
        place = conn.find_place(ref.place)
        if place is None:
            self.say(f"You are no longer in {ref.place}, so you cannot reply there.")
            return
        self.frame.servers.active = conn
        if conn.channel != place:
            conn.switch_to(place)
        self.replying = ref
        if argument:
            self.frame.commands.send_text(argument)
            return
        self.frame.input_box.SetFocus()
        self.say(
            f"Replying to {ref.whose()}: {ref.short()}. Type your reply and press Enter. /reply off stops."
        )

    def take_reply(self, conn: ServerConnection) -> MessageRef | None:
        """What the message you are sending replies to, if it is going where that message was."""
        ref = self.replying
        if ref is None or conn.channel is None or not ref.same_place(conn.profile.id, conn.channel):
            return None
        self.replying = None
        return ref

    # ---- the conversation window (release 3.10) ------------------------------------

    def thread(self) -> None:
        """/thread: the conversation the message belongs to, in a window."""
        found = self.ready("replies")
        if found is None:
            return
        conn, ref = found
        refs = conn.message_actions.memory.thread(ref)
        if len(refs) < 2:
            self.say(f"No replies to {ref.whose()} are known: {ref.short()}")
            return
        with ThreadDialog(self.frame, refs, ref) as dialog:
            if dialog.ShowModal() != wx.ID_OK or dialog.chosen is None:
                return
            chosen = dialog.chosen
        self.reply_to(conn, chosen)

    # ---- reactions (release 3.7) ---------------------------------------------------

    def react(self, argument: str) -> None:
        """/react [reaction]: with nothing, offers a list to choose from."""
        found = self.ready("reactions")
        if found is None:
            return
        conn, ref = found
        reaction = argument.strip()
        if reaction and reaction.isascii():  # a name, such as /react fire (release 7.6)
            found = emoji_support.find_one(self.frame, reaction)
            if found is None:
                self.say(f"No emoji called {reaction}.")
                return
            reaction = found[2]
            emoji_support.used(self.frame, reaction)
        reaction = reaction or self.choose_reaction(ref)
        if reaction:
            self.say(conn.message_actions.send_reaction(ref, reaction))

    def unreact(self, argument: str) -> None:
        """/unreact [reaction]: take back a reaction you gave (release 3.11), the latest if
        you do not say which."""
        found = self.ready("reactions")
        if found is not None:
            conn, ref = found
            self.say(conn.message_actions.take_back(ref, argument))

    def choose_reaction(self, ref: MessageRef) -> str:
        """Ask which reaction, from REACTIONS. "" if you cancel. One you already gave is
        marked: choosing it takes it back (release 3.11)."""
        conn = self.frame.buffers.connection(ref.server)
        names = [
            f"{name}: {emoji}"
            + (", yours, choose it to take it back" if conn and conn.message_actions.gave(ref, emoji) else "")
            for name, emoji in REACTIONS
        ]
        names.append(OTHER_EMOJI)  # release 7.6: the emoji list
        with wx.SingleChoiceDialog(
            self.frame, f"React to {ref.whose()}: {ref.short()}", "React", names
        ) as dialog:
            if dialog.ShowModal() != wx.ID_OK:
                return ""
            choice = dialog.GetSelection()
        if choice >= len(REACTIONS):
            return emoji_support.choose(self.frame)
        return REACTIONS[choice][1]

    # ---- deleting (release 3.6) ----------------------------------------------------

    def delete(self, argument: str) -> None:
        """/deletemessage [reason]: delete your message, after asking."""
        found = self.ready("deleting", own=True)
        if found is None:
            return
        conn, ref = found
        if not ref.own:
            self.say("Only your own messages can be deleted.")
            return
        question = (
            f"Delete your message: {ref.short()}?\n\n"
            "This cannot be undone. Programs that do not know about deleting will still show it."
        )
        if self.confirm(question):
            self.say(conn.message_actions.delete(ref, argument))

    def confirm(self, question: str) -> bool:
        answer = wx.MessageBox(
            question, "Delete message", wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, self.frame
        )
        return answer == wx.YES

    # ---- the message list's menu ---------------------------------------------------

    def on_menu(self, event: wx.ContextMenuEvent) -> None:
        """The Applications key in the message list: reply, react and delete, where switched
        on, and save (release 3.14)."""
        items = [(label, command) for feature, label, command in MENU if self.switched_on(feature)]
        if not items:
            event.Skip()
            return
        menu = wx.Menu()
        picked: list[str] = []
        for label, command in items:
            item = menu.Append(wx.ID_ANY, label)
            menu.Bind(wx.EVT_MENU, lambda _event, command=command: picked.append(command), item)
        line = self.frame.messages.GetSelection()
        self.frame.messages.PopupMenu(menu)
        menu.Destroy()
        if picked:  # run once the menu has gone, for the line it was opened on
            self.menu_line = line
            try:
                self.frame.commands.handle(picked[0])
            finally:
                self.menu_line = None
