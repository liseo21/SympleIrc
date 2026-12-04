"""Start Simple IRC Client. From this folder, type:  python main.py

The program itself lives in src\\simple_irc. This file just points Python at it,
so nothing needs installing first."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from simple_irc.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
