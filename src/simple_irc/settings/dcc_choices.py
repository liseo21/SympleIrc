"""The choices on the DCC tab of the settings window (release 1.2): where received
files go, the ports people connect to, and the address to give them.

Each is checked twice: as you type it in the settings window (the problem
functions, which say what is wrong), and when read from the settings file
(the clean functions, which quietly drop anything wrong). Blank means the
program works it out, which suits most people."""

from __future__ import annotations

import ipaddress
from pathlib import PureWindowsPath

LOWEST_PORT = 1024  # ports below this need the computer's administrator
MOST_PORTS = 1000  # the widest range of ports


def folder_problem(text: str) -> str:
    """What is wrong with a folder for received files, or ""."""
    text = text.strip()
    if not text:
        return ""
    if text.startswith(("\\\\", "//")):
        # Even looking at another computer's folder makes Windows offer it your sign-in.
        return "The folder for received files must be on this computer, not another one on the network."
    if not PureWindowsPath(text).is_absolute():
        return "The folder for received files needs its full path, such as C:\\Users\\you\\Documents."
    return ""


def parse_ports(text: str) -> tuple[int, int] | None:
    """A port, such as 5000, or a range, such as 5000-5010, as (first, last).
    None if blank or wrong."""
    first, dash, last = text.replace(" ", "").partition("-")
    if not first.isdigit() or (dash and not last.isdigit()):
        return None
    low, high = int(first), int(last) if dash else int(first)
    if not LOWEST_PORT <= low <= high <= 65535 or high - low >= MOST_PORTS:
        return None
    return low, high


def ports_problem(text: str) -> str:
    if not text.strip() or parse_ports(text) is not None:
        return ""
    return (
        f"Ports are a number from {LOWEST_PORT} to 65535, such as 5000, or a range of up to "
        f"{MOST_PORTS}, such as 5000-5010."
    )


def address_problem(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return "Your address is four numbers with dots between, such as 203.0.113.7, or an IPv6 address."
    if address.is_loopback or address.is_unspecified or address.is_multicast or address.is_link_local:
        return "That address is not one other people can reach you at."
    return ""


def clean_folder(raw: object) -> str:
    return raw.strip() if isinstance(raw, str) and not folder_problem(raw) else ""


def clean_ports(raw: object) -> str:
    if not isinstance(raw, str) or (ports := parse_ports(raw)) is None:
        return ""
    low, high = ports
    return str(low) if low == high else f"{low}-{high}"


def clean_address(raw: object) -> str:
    return (
        str(ipaddress.ip_address(raw.strip()))
        if isinstance(raw, str) and raw.strip() and not address_problem(raw)
        else ""
    )
