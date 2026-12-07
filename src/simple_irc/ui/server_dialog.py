"""The window for adding or changing one server.

Release 2.3 added second-choice nicknames, asking NickServ for your nickname
back (REGAIN), channel passwords (#secret password in the channels box), and
lines to send after connecting. Release 3.2 added signing in without sending
the password (SCRAM), and accepting a server's own certificate."""

import wx

from simple_irc.settings.settings_store import ServerProfile, validate_profile


class ServerDialog(wx.Dialog):
    def __init__(
        self, parent: wx.Window, profile: ServerProfile | None, other_names: list[str], title: str
    ) -> None:
        """profile is the server being changed, or None for a new one.
        other_names are the names already taken by the other servers."""
        super().__init__(parent, title=title)
        profile = profile or ServerProfile(name="", server="", channels="")
        self.other_names = other_names
        self.result: ServerProfile | None = None

        # Each label is created just before its box, so screen readers
        # use the label as the box's name. The & sets the Alt key.
        name_label = wx.StaticText(self, label="&Name for this server")
        self.name_box = wx.TextCtrl(self, value=profile.name, name="Name for this server")
        server_label = wx.StaticText(self, label="&Server address")
        self.server_box = wx.TextCtrl(self, value=profile.server, name="Server address")
        port_label = wx.StaticText(self, label="Por&t")
        self.port_box = wx.TextCtrl(self, value=str(profile.port), name="Port")
        nick_label = wx.StaticText(self, label="Nic&kname")
        self.nick_box = wx.TextCtrl(self, value=profile.nick, name="Nickname")
        alt_label = wx.StaticText(
            self, label="Second-choice n&icknames if yours is taken, separated by commas (optional)"
        )
        self.alt_box = wx.TextCtrl(self, value=profile.alt_nicks, name="Second-choice nicknames")
        channels_label = wx.StaticText(
            self, label="&Channels to join, separated by commas; one with a password as #secret password"
        )
        self.channels_box = wx.TextCtrl(self, value=profile.channels, name="Channels to join")
        account_label = wx.StaticText(
            self, label="&Login name, if the server needs you to sign in (blank uses your nickname)"
        )
        self.account_box = wx.TextCtrl(self, value=profile.account, name="Login name")
        password_label = wx.StaticText(
            self, label="&Password for signing in (saved locked to your Windows account)"
        )
        self.password_box = wx.TextCtrl(self, value=profile.password, style=wx.TE_PASSWORD, name="Password")
        certificate_label = wx.StaticText(
            self, label="Certificate &file for signing in without a password (optional)"
        )
        self.certificate_box = wx.TextCtrl(self, value=profile.certificate, name="Certificate file")
        self.browse_button = wx.Button(self, label="&Browse for a certificate file...")
        self.browse_button.Bind(wx.EVT_BUTTON, self.on_browse)
        proxy_label = wx.StaticText(
            self, label="Pro&xy, blank for none (tor, or socks5://host:port, or http://host:port)"
        )
        self.proxy_box = wx.TextCtrl(self, value=profile.proxy, name="Proxy")
        commands_label = wx.StaticText(
            self,
            label="C&ommands to send after connecting, one per line, such as /msg ChanServ invite #private",
        )
        self.commands_box = wx.TextCtrl(
            self,
            value=profile.connect_commands,
            style=wx.TE_MULTILINE,
            size=(-1, 70),
            name="Commands to send after connecting",
        )
        bouncer_label = wx.StaticText(
            self, label="Bo&uncer network to use, on a soju bouncer (blank for none)"
        )
        self.bouncer_box = wx.TextCtrl(self, value=profile.bouncer_network, name="Bouncer network")
        self.auto_box = wx.CheckBox(self, label="Connect &when the program starts")
        self.auto_box.SetValue(profile.autoconnect)
        self.regain_box = wx.CheckBox(
            self,
            label="If someone has your nickname, ask NickServ to give it back (&REGAIN; needs the password, "
            "and only once signing in worked)",
        )
        self.regain_box.SetValue(profile.regain)
        self.scram_box = wx.CheckBox(
            self,
            label="Sign in wit&hout sending my password (SCRAM), where the server offers it",
        )
        self.scram_box.SetValue(profile.scram)
        self.trust_box = wx.CheckBox(
            self,
            label="&Accept this server's own certificate if no authority vouches for it; "
            "remember it the first time, and refuse if it ever changes",
        )
        self.trust_box.SetValue(profile.trust_own_certificate)

        grid = wx.FlexGridSizer(cols=2, vgap=8, hgap=10)
        grid.AddGrowableCol(1)
        for label, box in [
            (name_label, self.name_box),
            (server_label, self.server_box),
            (port_label, self.port_box),
            (nick_label, self.nick_box),
            (alt_label, self.alt_box),
            (channels_label, self.channels_box),
            (account_label, self.account_box),
            (password_label, self.password_box),
            (certificate_label, self.certificate_box),
            (proxy_label, self.proxy_box),
            (commands_label, self.commands_box),
            (bouncer_label, self.bouncer_box),
        ]:
            grid.Add(label, 0, wx.ALIGN_CENTER_VERTICAL)
            grid.Add(box, 1, wx.EXPAND)
        self.server_box.SetMinSize((320, -1))

        self.boxes = {
            "name": self.name_box,
            "server": self.server_box,
            "port": self.port_box,
            "nick": self.nick_box,
            "account": self.account_box,
            "password": self.password_box,
            "certificate": self.certificate_box,
            "proxy": self.proxy_box,
            "alt_nicks": self.alt_box,
            "connect_commands": self.commands_box,
            "bouncer_network": self.bouncer_box,
        }
        self.Bind(wx.EVT_BUTTON, self.on_ok, id=wx.ID_OK)

        sizer = wx.BoxSizer(wx.VERTICAL)
        sizer.Add(grid, 0, wx.EXPAND | wx.ALL, 10)
        sizer.Add(self.browse_button, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.auto_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.regain_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.scram_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.trust_box, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        sizer.Add(self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL), 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizerAndFit(sizer)
        self.name_box.SetFocus()

    def on_browse(self, event: wx.CommandEvent) -> None:
        dialog = wx.FileDialog(
            self,
            "Choose your certificate file",
            wildcard="Certificate files (*.pem)|*.pem|All files (*.*)|*.*",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        )
        if dialog.ShowModal() == wx.ID_OK:
            self.certificate_box.SetValue(dialog.GetPath())
        dialog.Destroy()
        self.certificate_box.SetFocus()

    def on_ok(self, event: wx.CommandEvent) -> None:
        """Check the boxes before closing. If something is wrong, stay open."""
        profile, problem, field = validate_profile(
            {
                "name": self.name_box.GetValue(),
                "server": self.server_box.GetValue(),
                "port": self.port_box.GetValue(),
                "nick": self.nick_box.GetValue(),
                "channels": self.channels_box.GetValue(),
                "autoconnect": self.auto_box.GetValue(),
                "account": self.account_box.GetValue(),
                "password": self.password_box.GetValue(),
                "certificate": self.certificate_box.GetValue(),
                "proxy": self.proxy_box.GetValue(),
                "alt_nicks": self.alt_box.GetValue(),
                "regain": self.regain_box.GetValue(),
                "connect_commands": self.commands_box.GetValue(),
                "bouncer_network": self.bouncer_box.GetValue(),
                "scram": self.scram_box.GetValue(),
                "trust_own_certificate": self.trust_box.GetValue(),
            },
            self.other_names,
        )
        if problem is not None:
            wx.MessageBox(problem, "Check your settings", wx.OK | wx.ICON_WARNING, self)
            if field is not None:
                self.boxes[field].SetFocus()
            return
        self.result = profile
        event.Skip()  # everything is fine, so let the dialog close
