"""The battery (/battery, release 4.12) and the computer's volume (/volume,
release 4.13), asked of Windows straight away, with nothing installed.

  /battery          "Battery 64 percent, charging", or that there is none
  /volume           the computer's volume, and whether it is muted
  /volume 40        sets it to 40 out of 100
  /volume up, down  10 louder or quieter
  /volume mute      sound off, or back on

The volume is the whole computer's, for its main speakers or headphones: not
this program's own sounds (/soundvolume)."""

from __future__ import annotations

import ctypes
import re
import subprocess
import sys
from contextlib import nullcontext
from ctypes import POINTER, byref, c_float, c_int, c_void_p
from typing import TYPE_CHECKING

from simple_irc.ui.reminders import how_long

if TYPE_CHECKING:
    from simple_irc.ui.main_window import MainFrame

VOLUME_STEP = 10
NO_BATTERY = 128  # BatteryFlag: no system battery
CHARGING = 8  # BatteryFlag: charging
UNKNOWN = 255


class PowerStatus(ctypes.Structure):
    """SYSTEM_POWER_STATUS, from GetSystemPowerStatus."""

    _fields_ = (
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    )


def power_status() -> PowerStatus | None:
    """What Windows says about power, or None if it would not say."""
    if sys.platform == "darwin":
        try:
            output = mac_control("/usr/bin/pmset", "-g", "batt")
        except OSError:
            return None
        status = PowerStatus()
        match = re.search(r"(\d+)%\s*;\s*([^;]+)", output)
        if match is None:
            status.BatteryFlag = NO_BATTERY
        else:
            status.BatteryLifePercent = int(match[1])
            status.ACLineStatus = int("AC Power" in output)
            status.BatteryFlag = CHARGING if match[2].strip() == "charging" else 0
            duration = re.search(r"(\d+):(\d+) remaining", output)
            if duration:
                status.BatteryLifeTime = int(duration[1]) * 3600 + int(duration[2]) * 60
        return status
    if sys.platform != "win32":
        return None
    status = PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(byref(status)):
        return None
    return status


def battery_text(status: PowerStatus | None) -> str:
    """What you hear for /battery."""
    if status is None:
        system = "macOS" if sys.platform == "darwin" else "Windows"
        return f"{system} did not say about the battery."
    if (
        status.BatteryFlag & NO_BATTERY
        or status.BatteryFlag == UNKNOWN
        and status.BatteryLifePercent == UNKNOWN
    ):
        return "This computer has no battery: it runs on mains power."
    percent = "" if status.BatteryLifePercent == UNKNOWN else f" {status.BatteryLifePercent} percent"
    if status.BatteryFlag & CHARGING:
        state = "charging"
    elif status.ACLineStatus == 1:
        state = "plugged in"
    else:
        left = status.BatteryLifeTime  # seconds; all ones when Windows does not know
        state = "not plugged in"
        if 0 < left < 0xFFFFFFFF:
            state += f", about {how_long(max(1, round(left / 60)) * 60)} left"
    return f"Battery{percent}, {state}."


def battery(frame: MainFrame) -> None:
    """/battery."""
    frame.review.speak_now(battery_text(power_status()))


# ---- the computer's volume: Windows' audio endpoint, through COM by hand ----


class GUID(ctypes.Structure):
    _fields_ = (
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    )

    @classmethod
    def of(cls, text: str) -> GUID:
        parts = text.split("-")
        tail = bytes.fromhex(parts[3] + parts[4])
        return cls(int(parts[0], 16), int(parts[1], 16), int(parts[2], 16), (ctypes.c_ubyte * 8)(*tail))


CLSID_ENUMERATOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
IID_ENUMERATOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
IID_ENDPOINT_VOLUME = "5CDF2C82-841E-4546-9722-0CF74078229A"
CLSCTX_ALL = 23
E_RENDER, E_MULTIMEDIA = 0, 1
# Places in each COM object's table of functions (after IUnknown's three).
GET_DEFAULT_ENDPOINT = 4  # IMMDeviceEnumerator
ACTIVATE = 3  # IMMDevice
SET_SCALAR, GET_SCALAR, SET_MUTE, GET_MUTE = 7, 9, 14, 15  # IAudioEndpointVolume
RELEASE = 2


def call(thing: c_void_p, place: int, *args: object, types: tuple = ()) -> int:
    """Call function number place of a COM object; raise OSError if it fails."""
    table = ctypes.cast(thing, POINTER(POINTER(c_void_p))).contents
    function = ctypes.WINFUNCTYPE(ctypes.c_long, c_void_p, *types)(table[place])
    result = function(thing, *args)
    if result < 0:
        raise OSError(f"Windows said no ({result & 0xFFFFFFFF:#010x})")
    return result


class Volume:
    """The default speakers' or headphones' volume, while it is open: use with "with"."""

    def __init__(self) -> None:
        self.endpoint = c_void_p()
        self.opened: list[c_void_p] = []
        self.initialised = False

    def __enter__(self) -> Volume:
        if sys.platform != "win32":
            raise OSError("this needs Windows")
        # Done already for the window's thread; again only counts up, so count down after.
        self.initialised = ctypes.windll.ole32.CoInitialize(None) >= 0
        enumerator, device = c_void_p(), c_void_p()
        clsid, iid = GUID.of(CLSID_ENUMERATOR), GUID.of(IID_ENUMERATOR)
        ctypes.windll.ole32.CoCreateInstance(byref(clsid), None, CLSCTX_ALL, byref(iid), byref(enumerator))
        if not enumerator:
            raise OSError("Windows has no sound device to ask")
        self.opened.append(enumerator)
        call(
            enumerator,
            GET_DEFAULT_ENDPOINT,
            E_RENDER,
            E_MULTIMEDIA,
            byref(device),
            types=(c_int, c_int, c_void_p),
        )
        if not device:
            raise OSError("no speakers or headphones are set up")
        self.opened.append(device)
        endpoint_iid = GUID.of(IID_ENDPOINT_VOLUME)
        call(
            device,
            ACTIVATE,
            byref(endpoint_iid),
            CLSCTX_ALL,
            None,
            byref(self.endpoint),
            types=(c_void_p, ctypes.c_ulong, c_void_p, c_void_p),
        )
        self.opened.append(self.endpoint)
        return self

    def __exit__(self, *details: object) -> None:
        for thing in reversed(self.opened):
            if thing:
                call(thing, RELEASE)
        if self.initialised:
            ctypes.windll.ole32.CoUninitialize()

    @property
    def level(self) -> int:
        """0 to 100."""
        value = c_float()
        call(self.endpoint, GET_SCALAR, byref(value), types=(c_void_p,))
        return round(value.value * 100)

    @level.setter
    def level(self, percent: int) -> None:
        call(
            self.endpoint,
            SET_SCALAR,
            c_float(max(0, min(100, percent)) / 100),
            None,
            types=(c_float, c_void_p),
        )

    @property
    def muted(self) -> bool:
        value = c_int()
        call(self.endpoint, GET_MUTE, byref(value), types=(c_void_p,))
        return bool(value.value)

    @muted.setter
    def muted(self, on: bool) -> None:
        call(self.endpoint, SET_MUTE, int(on), None, types=(c_int, c_void_p))


def mac_control(*command: str) -> str:
    try:
        return subprocess.check_output(command, text=True, stderr=subprocess.DEVNULL, timeout=5).strip()
    except subprocess.SubprocessError as error:
        raise OSError("macOS could not read or change the requested setting") from error


class MacVolume:
    @property
    def level(self) -> int:
        value = mac_control("/usr/bin/osascript", "-e", "output volume of (get volume settings)")
        if not value.isdecimal():
            raise OSError("the current audio output has no volume control")
        return int(value)

    @level.setter
    def level(self, percent: int) -> None:
        mac_control("/usr/bin/osascript", "-e", f"set volume output volume {max(0, min(100, percent))}")

    @property
    def muted(self) -> bool:
        value = mac_control("/usr/bin/osascript", "-e", "output muted of (get volume settings)")
        if value not in ("true", "false"):
            raise OSError("the current audio output has no mute control")
        return value == "true"

    @muted.setter
    def muted(self, on: bool) -> None:
        mode = "with" if on else "without"
        mac_control("/usr/bin/osascript", "-e", f"set volume {mode} output muted")


def system_volume() -> Volume | nullcontext[MacVolume]:
    return nullcontext(MacVolume()) if sys.platform == "darwin" else Volume()


def volume_text(level: int, muted: bool) -> str:
    return f"The computer's volume is {level}{', and muted' if muted else ''}."


def volume(frame: MainFrame, argument: str) -> None:
    """/volume [number, up, down or mute]."""
    say = frame.review.speak_now
    word = argument.strip().lower()
    if word and word not in ("up", "down", "mute") and not (word.isdigit() and int(word) <= 100):
        say("Usage: /volume says the computer's volume; /volume 40 sets it; /volume up, down or mute.")
        return
    try:
        with system_volume() as sound:
            if word == "mute":
                sound.muted = not sound.muted
                say("The computer's sound is off." if sound.muted else f"Sound back on, at {sound.level}.")
                return
            if word in ("up", "down"):
                sound.level = sound.level + (VOLUME_STEP if word == "up" else -VOLUME_STEP)
            elif word:
                sound.level = int(word)
            say(volume_text(sound.level, sound.muted))
    except OSError as error:
        say(f"Could not reach the computer's volume: {error}")
