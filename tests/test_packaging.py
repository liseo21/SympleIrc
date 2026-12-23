# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""The packaging audit of 23 December 2026: the licences in the downloads (number 62, release
9.75), and what a source package may hold and its version (63 and 64, release 9.76). Also
what the workflow that builds the release on GitHub may do."""

import contextlib
import importlib
import io
import re
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import support

from simple_irc.app_info import VERSION

build_exe = importlib.import_module("build_exe")
build_linux = importlib.import_module("build_linux")


class LicenceTests(unittest.TestCase):
    def test_pythons_licence_is_copied(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "LICENSE.txt"
            source.write_text("Python's licence", encoding="utf-8")
            with mock.patch.object(build_exe.sys, "base_prefix", folder):
                build_exe.copy_licences(Path(folder) / "licenses")
            copied = Path(folder) / "licenses" / "Python" / "LICENSE.txt"
            self.assertEqual(copied.read_text(encoding="utf-8"), "Python's licence")

    def test_licences_of_the_software_inside_are_copied(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "LICENSE.txt").write_text("Python's licence", encoding="utf-8")
            with mock.patch.object(build_exe.sys, "base_prefix", folder):
                build_exe.copy_licences(Path(folder) / "licenses")
            for name in (
                "OpenSSL/LICENSE.txt",
                "Python/INCORPORATED-SOFTWARE.txt",
                "XZ-Utils/LICENSE.txt",
                "zlib-ng/LICENSE.txt",
                "wxWidgets/libjpeg.txt",
                "cryptography-Rust/LICENSES.txt",
            ):
                with self.subTest(name):
                    self.assertGreater((Path(folder) / "licenses" / name).stat().st_size, 500)

    def test_those_licences_are_for_the_locked_versions(self):
        """A new wxPython or cryptography can hold other software: look at its licences again."""
        readme = (build_exe.MORE_LICENCES / "README.md").read_text(encoding="utf-8")
        locked = {name.lower(): version for name, version in build_exe.locked_versions().items()}
        self.assertIn(f"- wxPython {locked['wxpython']}\n", readme)
        self.assertIn(f"- cryptography {locked['cryptography']},", readme)

    def test_build_stops_without_pythons_licence(self):
        with (
            tempfile.TemporaryDirectory() as empty,
            mock.patch.object(build_exe.sys, "base_prefix", empty),
            mock.patch.object(build_exe.sysconfig, "get_path", return_value=empty),
            self.assertRaises(SystemExit) as stopped,
        ):
            build_exe.python_licence()
        self.assertIn("LICENSE.txt", str(stopped.exception))

    def test_notices_name_every_package(self):
        notices = (support.ROOT / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8").lower()
        for package in build_exe.PACKAGES:
            with self.subTest(package):
                self.assertIn(package.lower(), notices)


class DebianLicenceTests(unittest.TestCase):
    """The Linux build's libraries, with a pretend Debian."""

    OWNERS = {
        "*/libgnutls.so.30": "libgnutls30:amd64: /usr/lib/x86_64-linux-gnu/libgnutls.so.30\n",
        # The renamed copy prismatoid brings is looked for by the name Debian gives it.
        "*/libdbus-1.so.3*": "diversion by x from: /a\nlibdbus-1-3:amd64: /usr/lib/libdbus-1.so.3\n",
    }

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.program = self.root / "SimpleIRC"
        (self.program / "_internal").mkdir(parents=True)
        for name in ("libgnutls.so.30", "libdbus-1-483264d9.so.3.19.13", "libwx_baseu-3.3.so.4"):
            self.add_library(name)
        self.documents = self.root / "doc"
        for package in ("libgnutls30", "libdbus-1-3"):
            (self.documents / package).mkdir(parents=True)
            text = "See /usr/share/common-licenses/LGPL-2.1."
            (self.documents / package / "copyright").write_text(text, encoding="utf-8")
        common = self.root / "usr/share/common-licenses"
        common.mkdir(parents=True)
        (common / "LGPL-2.1").write_text("the whole licence", encoding="utf-8")
        self.out = self.root / "licenses"
        patch = mock.patch.object(build_linux.subprocess, "run", side_effect=self.dpkg)
        patch.start()
        self.addCleanup(patch.stop)

    def add_library(self, name):
        (self.program / "_internal" / name).write_bytes(b"")

    def dpkg(self, command, **_options):
        return subprocess.CompletedProcess(command, 0, stdout=self.OWNERS.get(command[-1], ""), stderr="")

    def copy(self):
        build_linux.copy_debian_licences(self.program, self.out, self.documents, self.root)

    def test_each_library_brings_its_licence(self):
        self.copy()
        found = sorted(p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file())
        self.assertEqual(
            found, ["common-licenses/LGPL-2.1", "libdbus-1-3/copyright", "libgnutls30/copyright"]
        )

    def test_build_stops_at_an_unknown_library(self):
        self.add_library("libmystery.so.1")
        with self.assertRaises(SystemExit) as stopped:
            self.copy()
        self.assertIn("libmystery.so.1", str(stopped.exception))

    def test_build_stops_without_a_copyright_file(self):
        (self.documents / "libgnutls30" / "copyright").unlink()
        with self.assertRaises(SystemExit) as stopped:
            self.copy()
        self.assertIn("libgnutls30", str(stopped.exception))


class ThreadsDllTests(unittest.TestCase):
    """python3t.dll, which the first Windows build on GitHub left out."""

    def test_found_wherever_python_keeps_it(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(build_exe.sys, "base_prefix", folder):
            with self.assertRaises(SystemExit):
                build_exe.threads_dll()
            beside = Path(folder) / "python3t.dll"
            beside.touch()
            self.assertEqual(build_exe.threads_dll(), beside)
            inner = Path(folder) / "abi3t-compat" / "python3t.dll"
            inner.parent.mkdir()
            inner.touch()
            self.assertEqual(build_exe.threads_dll(), inner)


class CheckTests(unittest.TestCase):
    """build_exe.py's test of the new program, with a pretend one."""

    def run_check(self, code):
        def start(command, **options):
            report = Path(options["env"]["SIMPLE_IRC_CHECK_REPORT"])
            report.write_text("Python started.", encoding="utf-8")
            program = mock.Mock(pid=0)
            program.wait.side_effect = [code, 0]
            return program

        said = io.StringIO()
        with (
            mock.patch.object(build_exe.subprocess, "Popen", side_effect=start),
            mock.patch.object(build_exe.subprocess, "run") as run,
            mock.patch.object(build_exe, "windows_of", return_value=["An error box"]),
            contextlib.redirect_stdout(said),
        ):
            try:
                build_exe.check(Path("SimpleIRC.exe"))
            except SystemExit as stopped:
                return str(stopped), said.getvalue(), run
        return "", said.getvalue(), run

    def test_a_good_program_passes(self):
        self.assertEqual(self.run_check(0)[0], "")

    def test_a_failure_shows_what_the_program_wrote(self):
        why, said, _run = self.run_check(1)
        self.assertIn("exit code 1", why)
        self.assertIn("Python started.", said)

    def test_a_stuck_program_says_where_and_is_stopped(self):
        why, said, run = self.run_check(subprocess.TimeoutExpired("SimpleIRC.exe", 120))
        self.assertIn("did not finish", why)
        self.assertIn("An error box", said)
        self.assertIn("Python started.", said)
        self.assertEqual(run.called, build_exe.sys.platform == "win32")


class GitHubBuildTests(unittest.TestCase):
    """.github/workflows/build.yml, which builds the release files on GitHub."""

    def setUp(self):
        self.text = (support.ROOT / ".github/workflows/build.yml").read_text(encoding="utf-8")

    def test_it_can_only_read_and_never_starts_from_other_peoples_code(self):
        self.assertNotRegex(self.text, r":\s*write\b|write-all|secrets\.")
        self.assertIn("\npermissions:\n  contents: read\n", self.text)
        self.assertIn("\non:\n  push:\n    branches: [dev]\n  workflow_dispatch:\n\n", self.text)

    def test_every_action_is_named_by_its_commit(self):
        actions = re.findall(r"uses: (\S+)", self.text)
        self.assertTrue(actions)
        for action in actions:
            with self.subTest(action):
                self.assertRegex(action, r"^actions/[\w-]+@[0-9a-f]{40}$")

    def test_python_is_the_one_whose_licences_are_kept(self):
        readme = (build_exe.MORE_LICENCES / "README.md").read_text(encoding="utf-8")
        version = re.search(r'python-version: "([\d.]+)"', self.text)
        assert version is not None
        self.assertIn(f"- Python {version[1]},", readme)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.project = tomllib.loads((support.ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_version_comes_from_app_info(self):
        self.assertNotIn("version", self.project["project"])
        self.assertIn("version", self.project["project"]["dynamic"])
        path = support.ROOT / self.project["tool"]["hatch"]["version"]["path"]
        self.assertIn(f'\nVERSION = "{VERSION}"', path.read_text(encoding="utf-8"))

    def test_source_package_holds_only_what_is_named(self):
        sdist = self.project["tool"]["hatch"]["build"]["targets"]["sdist"]
        self.assertEqual(
            sdist["only-include"], ["src/simple_irc", "main.py", "USER-GUIDE.md", "RELEASE-NOTES.md"]
        )


if __name__ == "__main__":
    unittest.main()
