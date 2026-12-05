"""Run every check on the code with one command, from the project folder:

    .venv\\Scripts\\python check.py          check only: change nothing
    .venv\\Scripts\\python check.py --fix    first tidy the layout and fix what ruff can

It runs, in order: ruff format (layout), ruff check (style and likely mistakes),
pyright (type mistakes) and the tests. Each one runs even if an earlier one
failed, and a short summary at the end says which passed. The exit code is 0
only if all of them passed, so this also works in a git hook.

hooks/pre-commit runs it on exactly what is staged before every commit, and
refuses the commit if anything fails. Git uses it after, once per copy:

    git config core.hooksPath hooks
"""

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def checks(fix: bool) -> list[tuple[str, list[str]]]:
    python = sys.executable
    layout = ["ruff", "format"] if fix else ["ruff", "format", "--check"]
    style = ["ruff", "check", "--fix"] if fix else ["ruff", "check"]
    return [
        ("layout (ruff format)", [python, "-m", *layout]),
        ("style (ruff check)", [python, "-m", *style]),
        ("types (pyright)", [python, "-m", "pyright"]),
        # faulthandler: if the tests ever crash, it says which test and where
        ("tests (unittest)", [python, "-X", "faulthandler", "-m", "unittest", "discover", "-s", "tests"]),
    ]


def main(args: list[str]) -> int:
    unknown = [a for a in args if a != "--fix"]
    if unknown:
        print("Unknown option:", " ".join(unknown))
        print(__doc__)
        return 2
    results = []
    for name, command in checks("--fix" in args):
        print(f"\n==== {name} ====", flush=True)
        started = time.monotonic()
        try:
            passed = subprocess.run(command, cwd=ROOT).returncode == 0
        except OSError as error:
            print(f"Could not run it: {error}")
            passed = False
        results.append((name, passed, time.monotonic() - started))

    print("\n==== summary ====")
    for name, passed, seconds in results:
        print(f"{'passed' if passed else 'FAILED'}  {name}  ({seconds:.1f} s)")
    failed = sum(not passed for _, passed, _ in results)
    print("All checks passed." if not failed else f"{failed} check{'s' if failed > 1 else ''} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
