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

This computer's processor (an Intel Core i9-14900KF) has a known fault that
now and then makes Python itself go wrong, inside its own code; see "the rare
test crash" in PLAN.md. When the tests fail only in that way, they are run
again, at most twice more, and it says so. Any other failure fails at once.
"""

import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = "tests (unittest)"
TRIES = 3  # the tests, run again at most twice when only the processor fault broke them

# The processor fault damages Python's memory; it shows up in the line of Python's
# own code that the tests run most, in dataclasses.fields.
FAULT_LINE = "f._field_type is _FIELD"
CRASH = "Windows fatal exception: access violation"
FAILURE = re.compile(r"^(?:FAIL|ERROR): .*?(?=^(?:FAIL|ERROR): |^-{20,}\nRan )", re.M | re.S)


def processor_fault(output: str) -> bool:
    """Whether the tests went wrong only in the way the processor fault does: a crash
    inside Python's own files, or failures that all happened in Python's dataclasses
    code. A failure in the program's own code, or anywhere else, is not this."""
    if CRASH in output:
        current = output.split("Current thread", 1)[-1]
        frames = re.findall(r'File "([^"]+)"', current)
        return bool(frames) and not frames[0].startswith(str(ROOT))
    failures = FAILURE.findall(output)
    return bool(failures) and all(FAULT_LINE in failure for failure in failures)


def run_tests(command: list[str]) -> bool:
    """Run the tests, showing what they print. Run them again if only the
    processor fault broke them (see processor_fault)."""
    for attempt in range(1, TRIES + 1):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors="replace")
        output = result.stdout + result.stderr
        print(output, end="", flush=True)
        if result.returncode == 0:
            return True
        if not processor_fault(output):
            return False
        then = "Running the tests again." if attempt < TRIES else "It happened every time."
        print(
            "\nThat was the processor fault (see PLAN.md), not the program: Python went wrong "
            f"inside its own code. {then}",
            flush=True,
        )
    return False


def checks(fix: bool) -> list[tuple[str, list[str]]]:
    python = sys.executable
    layout = ["ruff", "format"] if fix else ["ruff", "format", "--check"]
    style = ["ruff", "check", "--fix"] if fix else ["ruff", "check"]
    return [
        ("layout (ruff format)", [python, "-m", *layout]),
        ("style (ruff check)", [python, "-m", *style]),
        ("types (pyright)", [python, "-m", "pyright"]),
        # faulthandler: if the tests ever crash, it says which test and where
        (TESTS, [python, "-X", "faulthandler", "-m", "unittest", "discover", "-s", "tests"]),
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
            passed = (
                run_tests(command) if name == TESTS else subprocess.run(command, cwd=ROOT).returncode == 0
            )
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
