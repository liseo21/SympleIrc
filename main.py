# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""Start Simple IRC Client from this folder with python main.py.

Load the client from src without installing it as a package."""

import faulthandler
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

# While build_exe.py tests a new program with --check, it names a file here. If the program is
# still busy after a minute, Python writes there what it was doing. It is set before anything
# else loads, as that is where a program can get stuck.
CHECK_REPORT = os.environ.get("SIMPLE_IRC_CHECK_REPORT", "") if "--check" in sys.argv[1:] else ""
if CHECK_REPORT:
    _report = open(CHECK_REPORT, "w", encoding="utf-8")  # noqa: SIM115 (open until the end)
    print("Python started.", file=_report, flush=True)
    faulthandler.dump_traceback_later(60, file=_report)
    sys.stderr = sys.stderr or _report  # the windowed exe has none, so its reason would be lost

from simple_irc.__main__ import main  # noqa: E402

if CHECK_REPORT:
    print("Everything loaded.", file=_report, flush=True)

if __name__ == "__main__":
    try:
        main()
    finally:
        if CHECK_REPORT:
            print("The check ended.", file=_report, flush=True)
