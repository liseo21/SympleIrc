"""The computer (/pc, release 4.15), a coin (/flip, release 4.16), and the
Wi-Fi (/wifi, release 4.17).

  /pc            how long since the computer started, how much memory is used,
                 and the free space on the drive Windows is on
  /flip          heads or tails, just for you; /flip send sends it to the
                 channel, as /roll send does
  /wifi          the Wi-Fi network you are on, and its signal"""

from __future__ import annotations

import ctypes
import os
import random
import re
import shutil
import subprocess
import sys
import time
from typing import TYPE_CHECKING

from simple_irc.ui.battery_volume import mac_control
from simple_irc.ui.lag_calc_dice import sending
from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

GB = 1024**3  # as Windows' own File Explorer counts them


class MemoryStatus(ctypes.Structure):
    """MEMORYSTATUSEX, from GlobalMemoryStatusEx."""

    _fields_ = (
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    )


def size_words(size: float) -> str:
    """ "120 GB", "7.9 GB", "3.6 TB": a place after the point only below 10, and TB from 1000 GB."""
    amount = size / GB
    if amount >= 1000:
        return f"{amount / 1024:.1f} TB".replace(".0 TB", " TB")
    return f"{amount:.1f} GB".replace(".0 GB", " GB") if amount < 10 else f"{amount:.0f} GB"


def up_words(seconds: float) -> str:
    """ "3 days and 4 hours", "2 hours and 5 minutes"."""
    days, rest = divmod(int(seconds), 86400)
    if not days:
        return how_long(max(60, round(rest / 60) * 60))
    hours = rest // 3600
    day_part = f"{days} day{'' if days == 1 else 's'}"
    return f"{day_part} and {hours} hour{'' if hours == 1 else 's'}" if hours else day_part


def pc_text(
    up_seconds: float | None, memory: tuple[int, int, int] | None, disk: tuple[str, int, int] | None
) -> str:
    """What you hear for /pc: memory is (percent used, total, free); disk is (drive, total, free)."""
    parts = []
    if up_seconds is not None:
        parts.append(f"On for {up_words(up_seconds)}, since it last started.")
    if memory is not None:
        used, total, _ = memory
        parts.append(f"Memory {used} percent used, of {size_words(total)}.")
    if disk is not None:
        drive, total, free = disk
        parts.append(f"Drive {drive} has {size_words(free)} free, of {size_words(total)}.")
    return " ".join(parts) or "Windows did not say about the computer."


def pc_facts() -> tuple[float | None, tuple[int, int, int] | None, tuple[str, int, int] | None]:
    """How long it has been on, its memory and its main drive, asked of Windows now."""
    up = memory = disk = None
    if sys.platform == "win32":
        kernel = ctypes.windll.kernel32
        kernel.GetTickCount64.restype = ctypes.c_ulonglong
        up = kernel.GetTickCount64() / 1000
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if kernel.GlobalMemoryStatusEx(ctypes.byref(status)):
            memory = (status.dwMemoryLoad, status.ullTotalPhys, status.ullAvailPhys)
    elif sys.platform == "darwin":
        import psutil

        up = max(0, time.time() - psutil.boot_time())
        ram = psutil.virtual_memory()
        memory = (round(ram.percent), ram.total, ram.available)
    drive = os.environ.get("SYSTEMDRIVE", "C:") if sys.platform == "win32" else "/"
    try:
        usage = shutil.disk_usage(drive + "\\" if sys.platform == "win32" else drive)
        disk = (drive.rstrip(":"), usage.total, usage.free)
    except OSError:
        pass
    return up, memory, disk


def pc(frame: MainFrame) -> None:
    """/pc."""
    frame.review.speak_now(pc_text(*pc_facts()))


def flip(frame: MainFrame, argument: str) -> None:
    """/flip [send]."""
    send, rest = sending(argument)
    if rest:
        frame.review.speak_now("Usage: /flip tosses a coin; /flip send sends it to the channel.")
        return
    side = random.choice(("heads", "tails"))
    if send:
        frame.commands.send_text(f"flipped a coin: {side}")
    else:
        frame.review.speak_now(side.capitalize() + ".")


# netsh's own words are in the Windows language; SSID is the same in all, and the
# signal is the line ending in a percent.
SSID = re.compile(r"^\s*SSID\s*:\s*(.*?)\s*$", re.MULTILINE)
SIGNAL = re.compile(r":\s*(\d{1,3})\s*%\s*$", re.MULTILINE)


def wifi_text(output: str) -> str:
    """What you hear for /wifi, from what netsh wlan show interfaces printed."""
    if "location" in output.lower() and not SSID.search(output):
        return (
            "Windows will only say the Wi-Fi network with location turned on for apps: "
            "Windows Settings, Privacy and security, Location."
        )
    network = SSID.search(output)
    if network is None or not network.group(1):
        return "You are not on Wi-Fi: this computer has no Wi-Fi, or it is not connected."
    signal = SIGNAL.search(output)
    strength = f", signal {signal.group(1)} percent" if signal else ""
    return f"Connected to {network.group(1)}{strength}."


def ask_netsh() -> str:
    """What netsh says about the Wi-Fi; raises OSError if it cannot run."""
    try:
        done = subprocess.run(
            ["netsh", "wlan", "show", "interfaces"],
            capture_output=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except subprocess.SubprocessError as error:
        raise OSError(str(error)) from error
    return (done.stdout + done.stderr).decode("oem" if sys.platform == "win32" else "utf-8", "replace")


def wifi(frame: MainFrame) -> None:
    """/wifi."""
    say = frame.review.speak_now
    if sys.platform == "darwin":
        try:
            ports = mac_control("/usr/sbin/networksetup", "-listallhardwareports")
            device = re.search(r"Hardware Port: Wi-Fi\nDevice: (en\d+)", ports)
            if device:
                state = mac_control("/usr/sbin/networksetup", "-getairportnetwork", device[1])
                network = state.removeprefix("Current Wi-Fi Network: ")
                if network != state:
                    say(f"Connected to {network}.", as_written=True)
                    return
            say("macOS did not report a connected Wi-Fi network.")
        except OSError as error:
            say(f"Could not ask macOS about Wi-Fi: {error}")
        return
    if sys.platform != "win32":
        say("/wifi needs Windows or macOS.")
        return
    try:
        say(wifi_text(ask_netsh()), as_written=True)
    except OSError as error:
        say(f"Could not ask Windows about the Wi-Fi: {error}")
