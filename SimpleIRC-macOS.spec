# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

# PyInstaller uses this file when build_macos.py is run.
from importlib.util import find_spec
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH)
sys.path.insert(0, str(root / "src"))
from simple_irc.app_info import VERSION
datas, binaries, hidden = collect_all("prism")
native = Path(find_spec("prism").origin).parent / "_native"
binaries.extend((str(path), "prism/_native") for path in native.glob("_prism_cffi*.so"))
datas.extend([
    (str(root / "src/simple_irc/ui/mac_media.js"), "simple_irc/ui"),
    (str(root / "src/simple_irc/ui/simple_irc.ico"), "simple_irc/ui"),
    (str(root / "RELEASE-NOTES.md"), "."),
])
analysis = Analysis(
    [str(root / "main.py")],
    pathex=[str(root / "src")],
    binaries=binaries,
    datas=datas,
    # Use PyInstaller's cryptography hook for metadata and native dependencies.
    hiddenimports=[*hidden, "_cffi_backend", "cryptography"],
)
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="SimpleIRC",
    console=False,
)
files = COLLECT(exe, analysis.binaries, analysis.datas, name="SimpleIRC")
app = BUNDLE(
    files,
    name="SimpleIRC.app",
    bundle_identifier="org.sympleirc.client",
    version=VERSION,
    info_plist={
        "CFBundleDisplayName": "Simple IRC Client",
        "NSAppleEventsUsageDescription": "Simple IRC reads and controls Music or Spotify when you ask.",
    },
)
