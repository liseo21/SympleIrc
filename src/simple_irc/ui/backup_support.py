"""Back up and restore (release 2.10): /backup and /restore, and the two buttons
on the Servers tab of settings. The files themselves are settings/backup.py."""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import wx

from simple_irc.settings import backup

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

WILDCARD = "Backups (*.zip)|*.zip|All files (*.*)|*.*"


class Backups:
    def __init__(self, frame: MainFrame) -> None:
        self.frame = frame

    def say(self, text: str) -> None:
        self.frame.add_message(text, speak=True)

    def choose(self, parent: wx.Window, saving: bool) -> str:
        """Ask where to save a backup, or which to restore. "" if you changed your mind."""
        if saving:
            name = f"SimpleIRC-backup-{datetime.date.today().isoformat()}.zip"
            style = wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT
            title = "Back up your settings to"
        else:
            name, style, title = "", wx.FD_OPEN | wx.FD_FILE_MUST_EXIST, "Restore your settings from"
        with wx.FileDialog(parent, title, defaultFile=name, wildcard=WILDCARD, style=style) as dialog:
            return dialog.GetPath() if dialog.ShowModal() == wx.ID_OK else ""

    def typed_path(self, argument: str) -> str:
        """A file named after /backup or /restore. One without a folder is in Documents."""
        text = argument.strip().strip('"')
        if not text:
            return ""
        path = Path(text)
        return str(path if path.is_absolute() else Path.home() / "Documents" / path)

    def ask(self, parent: wx.Window, question: str, title: str) -> bool:
        answer = wx.MessageBox(question, title, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent)
        return answer == wx.YES

    # ---- backing up -------------------------------------------------------------------

    def back_up(self, argument: str = "", parent: wx.Window | None = None) -> None:
        """/backup [file]: one zip of your settings, sounds, scripts and spelling words."""
        parent = parent or self.frame
        path = self.typed_path(argument) or self.choose(parent, saving=True)
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        logs = backup.has_logs() and self.ask(
            parent, "Put your chat logs in the backup too? They can make it much bigger.", "Back up"
        )
        try:
            count = backup.make_backup(Path(path), logs)
        except (OSError, ValueError) as problem:
            why = problem.strerror if isinstance(problem, OSError) and problem.strerror else problem
            self.say(f"The backup could not be made: {why}")
            return
        self.say(
            f"Backed up {count} file{'s' if count != 1 else ''} to {path}. Saved passwords are not in it, "
            "as they are protected by the account that saved them."
        )

    # ---- restoring ----------------------------------------------------------------------

    def restore(self, argument: str = "") -> None:
        """/restore [file]: put a backup back, after asking."""
        frame = self.frame
        path = self.typed_path(argument) or self.choose(frame, saving=False)
        if not path:
            return
        infos, problem = backup.check_backup(Path(path))
        if problem is not None:
            self.say(problem)
            return
        scripts = backup.script_count(infos)
        warning = (
            f" It has {scripts} script{'s' if scripts != 1 else ''}, which will run if scripts are on in "
            "the backup. Only restore a backup you made yourself or trust."
            if scripts
            else ""
        )
        question = (
            f"Restore your settings from {Path(path).name}? Your settings, sounds, scripts and "
            "spelling words are replaced by the backup's. Servers in both, with the same address and "
            "account, keep the password saved now." + warning
        )
        if not self.ask(frame, question, "Restore"):
            return
        frame.scripting.stop()  # saves its variables now, not over the backup's
        count, problem = backup.restore_backup(Path(path))
        if problem is not None:
            frame.scripting.start()
            self.say(problem)
            return
        frame.settings_restored()
        self.say(f"Restored {count} file{'s' if count != 1 else ''} from the backup.")
