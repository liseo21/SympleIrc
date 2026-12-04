"""Start Simple IRC Client. From this folder, type:  python main.py

The program itself lives in src\\simple_irc. This file just points Python at it,
so nothing needs installing first."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from simple_irc.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
