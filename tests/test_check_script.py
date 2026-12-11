"""check.py runs the tests again only when the processor fault broke them (see
"the rare test crash" in PLAN.md), never for a real failure."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import check  # noqa: E402

LINE = "-" * 70
PYTHON_LIB = r"C:\Python315\Lib"

FAULT_FAILURE = f"""..F..
{"=" * 70}
FAIL: test_every_setting_with_every_wrong_value (test_robustness.SettingsFileTests)
{LINE}
Traceback (most recent call last):
  File "{ROOT}\\tests\\test_robustness.py", line 159, in tearDown
AssertionError: 1 different problem(s):

AttributeError: '_FIELD_BASE' object has no attribute '_field_type'
    return tuple(f for f in fields.values() if f._field_type is _FIELD)

{LINE}
Ran 1621 tests in 77.463s

FAILED (failures=1)
"""

REAL_FAILURE = f"""..F..
{"=" * 70}
FAIL: test_bind_a_script_alias (test_keys.KeyWindowTests.test_bind_a_script_alias)
{LINE}
Traceback (most recent call last):
  File "{ROOT}\\tests\\test_keys.py", line 153, in test_bind_a_script_alias
AssertionError: 'Control+F3 now does /hi. It was /tonext.' != 'Control+F3 now does /hi.'

{LINE}
Ran 1621 tests in 76.352s

FAILED (failures=1)
"""


def crash(top: str) -> str:
    return f"""....Windows fatal exception: access violation

Thread 0x0000393c [simple-irc network] (most recent call first):
  File "{PYTHON_LIB}\\asyncio\\windows_events.py", line 771 in _poll

Current thread 0x00003734 (most recent call first):
  File "{top}", line 1480 in fields
  File "{ROOT}\\tests\\test_robustness.py", line 561 in check_usable
"""


class ProcessorFaultTests(unittest.TestCase):
    def test_fault_failure(self):
        self.assertTrue(check.processor_fault(FAULT_FAILURE))

    def test_real_failure(self):
        self.assertFalse(check.processor_fault(REAL_FAILURE))

    def test_fault_with_a_real_failure(self):
        both = FAULT_FAILURE.replace(
            f"{LINE}\nRan", REAL_FAILURE.split("..F..\n", 1)[1].split(f"{LINE}\nRan")[0] + f"{LINE}\nRan"
        )
        self.assertEqual(both.count("FAIL: "), 2)
        self.assertFalse(check.processor_fault(both))

    def test_crash_in_python(self):
        self.assertTrue(check.processor_fault(crash(PYTHON_LIB + r"\dataclasses.py")))

    def test_crash_in_the_program(self):
        self.assertFalse(
            check.processor_fault(crash(str(ROOT / "src" / "simple_irc" / "ui" / "main_window.py")))
        )

    def test_passing(self):
        self.assertFalse(check.processor_fault("....\nRan 10 tests in 1.0s\n\nOK\n"))


if __name__ == "__main__":
    unittest.main()
