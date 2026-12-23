# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""The Linux release (release 9.51): build_linux.py's packing, the shared checksums file,
install.sh, and the built program giving programs it starts their own libraries back."""

import contextlib
import importlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support

from simple_irc import __main__ as start

# The build scripts are beside the tests' folder, found once support is imported.
build_exe = importlib.import_module("build_exe")
build_linux = importlib.import_module("build_linux")

INSTALL = support.ROOT / "tools" / "linux-build" / "install.sh"
SH = shutil.which("sh")


class NamesTests(unittest.TestCase):
    def test_names_carry_the_version_and_processor(self):
        name = build_linux.release_name("x86_64")
        self.assertEqual(name, f"SimpleIRC-{build_exe.VERSION}-linux-x86_64")
        self.assertEqual(build_linux.archive_name("x86_64"), build_linux.release_name("x86_64") + ".tar.gz")

    def test_arm_builds_in_the_arm_debian(self):
        # Release 9.57: --arm builds and runs the ARM image, and finds the aarch64 archive.
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            (dist / build_linux.archive_name("aarch64")).write_bytes(b"built")
            with (
                mock.patch.object(build_linux, "docker", return_value="docker"),
                mock.patch.object(build_linux.subprocess, "run") as run,
            ):
                build_linux.build_image("aarch64")
                found = build_linux.build_in_container(dist, "aarch64")
        built, ran = run.call_args_list[0].args[0], run.call_args_list[1].args[0]
        self.assertEqual(built[1:5], ["build", "--platform", "linux/arm64", "-t"])
        self.assertEqual(built[5], "simpleirc-linux-build-aarch64")
        self.assertIn("linux/arm64", ran)
        self.assertIn("simpleirc-linux-build-aarch64", ran)
        self.assertEqual(found.name, build_linux.archive_name("aarch64"))
        self.assertEqual(build_linux.image("x86_64"), "simpleirc-linux-build", "the usual build is unchanged")

    @unittest.skipIf(sys.platform == "win32", "Docker on Windows uses the image's own user")
    def test_the_user_in_the_container_has_a_name(self):
        """GitHub's Linux computers run as a user the image does not know, and D-Bus, which
        --check needs, refuses to start for a user with no name."""
        seen = {}

        def run(command, **_options):
            volume = next(part for part in command if part.endswith(":/etc/passwd:ro"))
            seen["names"] = Path(volume.removesuffix(":/etc/passwd:ro")).read_text(encoding="utf-8")
            seen["user"] = command[command.index("--user") + 1]

        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            (dist / build_linux.archive_name("x86_64")).write_bytes(b"built")
            with (
                mock.patch.object(build_linux, "docker", return_value="docker"),
                mock.patch.object(build_linux.subprocess, "run", side_effect=run),
            ):
                build_linux.build_in_container(dist)
        self.assertEqual(seen["names"].split(":")[2:4], seen["user"].split(":"))

    def test_the_files_it_needs_are_there(self):
        tools = support.ROOT / "tools" / "linux-build"
        for path in (INSTALL, tools / "Dockerfile", support.ROOT / "SimpleIRC-linux.spec"):
            self.assertTrue(path.is_file(), path)

    def test_dockerfile_installs_the_lock_file_and_names_its_debian_by_checksum(self):
        text = (support.ROOT / "tools/linux-build/Dockerfile").read_text(encoding="utf-8")
        self.assertIn("--require-hashes", text)
        self.assertIn("requirements-build.txt", text)
        self.assertRegex(text, r"FROM python@sha256:[0-9a-f]{64}")
        # Debian's SDL2 would make the program need sound libraries many Linuxes lack.
        self.assertNotIn("libsdl", text)

    def test_scripts_keep_linux_line_endings(self):
        attributes = (support.ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("tools/linux-build/** text eol=lf", attributes)
        self.assertNotIn(b"\r\n", INSTALL.read_bytes())


class PackTests(unittest.TestCase):
    def test_archive_is_tidy(self):
        with tempfile.TemporaryDirectory() as folder:
            release = Path(folder) / "SimpleIRC-1-linux-x86_64"
            (release / "SimpleIRC" / "_internal").mkdir(parents=True)
            (release / "SimpleIRC" / "SimpleIRC").write_text("program")
            (release / "SimpleIRC" / "_internal" / "libwx.so.4").write_text("library")
            (release / "install.sh").write_text("script")
            (release / "USER-GUIDE.md").write_text("guide")
            archive = build_linux.pack(release, Path(folder) / "out.tar.gz")
            with tarfile.open(archive) as tar:
                members = {member.name: member for member in tar.getmembers()}
        top = "SimpleIRC-1-linux-x86_64"
        self.assertEqual(members[f"{top}/SimpleIRC/SimpleIRC"].mode, 0o755)
        self.assertEqual(members[f"{top}/install.sh"].mode, 0o755)
        self.assertEqual(members[f"{top}/SimpleIRC/_internal/libwx.so.4"].mode, 0o755)
        self.assertEqual(members[f"{top}/USER-GUIDE.md"].mode, 0o644)
        self.assertEqual(members[top].mode, 0o755)
        for member in members.values():
            self.assertEqual((member.uid, member.gid, member.uname), (0, 0, ""))
            self.assertTrue(member.name.startswith(top))


class ChecksumsTests(unittest.TestCase):
    """The Windows and Linux builds share one checksums file, in either order."""

    def test_each_build_adds_its_own_lines(self):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            setup = dist / f"SimpleIRC-{build_exe.VERSION}-setup.exe"
            linux = dist / build_linux.archive_name("x86_64")
            setup.write_bytes(b"windows")
            linux.write_bytes(b"linux")
            build_exe.write_checksums([setup])
            path = build_exe.write_checksums([linux])
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual([line.split()[1] for line in lines], [setup.name, linux.name])
            # Building Linux again replaces its line, and keeps the Windows one.
            linux.write_bytes(b"linux again")
            lines = build_exe.write_checksums([linux]).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            from hashlib import sha256

            self.assertIn(sha256(b"linux again").hexdigest().upper(), lines[1])

    def test_lines_for_files_no_longer_there_are_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder)
            gone = f"SimpleIRC-{build_exe.VERSION}.zip"
            (dist / f"SimpleIRC-{build_exe.VERSION}-checksums.txt").write_text(f"{'A' * 64}  {gone}\n")
            linux = dist / build_linux.archive_name("x86_64")
            linux.write_bytes(b"linux")
            text = build_exe.write_checksums([linux]).read_text(encoding="utf-8")
            self.assertNotIn(gone, text)


def built():
    return mock.patch.object(start.sys, "frozen", True, create=True)


@contextlib.contextmanager
def linux_and_built():
    with mock.patch.object(start.sys, "platform", "linux"), built():
        yield


class LibraryPathTests(unittest.TestCase):
    def test_built_linux_program_gives_back_the_path_it_was_started_with(self):
        environment = {
            "LD_LIBRARY_PATH": "/opt/SimpleIRC/_internal:/usr/local/lib",
            "LD_LIBRARY_PATH_ORIG": "/usr/local/lib",
        }
        with linux_and_built():
            start.give_back_library_path(environment)
        self.assertEqual(environment, {"LD_LIBRARY_PATH": "/usr/local/lib"})

    def test_none_before_means_none_after(self):
        environment = {"LD_LIBRARY_PATH": "/opt/SimpleIRC/_internal"}
        with linux_and_built():
            start.give_back_library_path(environment)
        self.assertEqual(environment, {})

    def test_source_code_and_other_systems_are_left_alone(self):
        environment = {"LD_LIBRARY_PATH": "/somewhere"}
        with mock.patch.object(start.sys, "platform", "linux"):
            start.give_back_library_path(environment)  # not frozen: run from the source code
        with mock.patch.object(start.sys, "platform", "win32"), built():
            start.give_back_library_path(environment)
        self.assertEqual(environment, {"LD_LIBRARY_PATH": "/somewhere"})


@unittest.skipIf(sys.platform == "win32" or SH is None, "install.sh runs on Linux and macOS")
class InstallScriptTests(unittest.TestCase):
    """install.sh in a pretend home folder, with a pretend program."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="simpleirc-install-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.home = self.folder / "home"
        self.home.mkdir()
        self.unpacked = self.folder / "SimpleIRC-1-linux-x86_64"
        (self.unpacked / "SimpleIRC").mkdir(parents=True)
        program = self.unpacked / "SimpleIRC" / "SimpleIRC"
        program.write_text("#!/bin/sh\necho one\n")
        program.chmod(0o755)
        (self.unpacked / "SimpleIRC" / "RELEASE-NOTES.md").write_text("# Notes\n\n## NEW IN 9.99\n")
        (self.unpacked / "USER-GUIDE.md").write_text("guide")
        shutil.copyfile(INSTALL, self.unpacked / "install.sh")
        self.settings = self.home / ".config" / "SimpleIRC"
        self.settings.mkdir(parents=True)
        (self.settings / "settings.json").write_text("{}")

    def run_script(self, *arguments, script=None):
        environment = {
            "HOME": str(self.home),
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "SIMPLE_IRC_AS_ROOT": "1",
        }
        command = [str(SH), str(script or self.unpacked / "install.sh"), *arguments]
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=60)

    @property
    def place(self):
        return self.home / ".local" / "share" / "simple-irc"

    def test_install_update_and_remove(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Simple IRC Client 9.99 is installed.", result.stdout)
        self.assertIn("applications menu", result.stdout)
        self.assertTrue((self.place / "SimpleIRC").is_file())
        self.assertTrue((self.place / "USER-GUIDE.md").is_file())
        command = self.home / ".local" / "bin" / "simple-irc"
        self.assertEqual(subprocess.run([str(command)], capture_output=True, text=True).stdout, "one\n")
        entry = (self.home / ".local/share/applications/simple-irc.desktop").read_text()
        self.assertIn("Name=Simple IRC Client", entry)
        self.assertIn(f'Exec="{self.place}/SimpleIRC"', entry)

        # A newer version's install.sh updates it.
        (self.unpacked / "SimpleIRC" / "SimpleIRC").write_text("#!/bin/sh\necho two\n")
        result = self.run_script()
        self.assertIn("is updated.", result.stdout)
        self.assertEqual(subprocess.run([str(command)], capture_output=True, text=True).stdout, "two\n")
        self.assertFalse(self.place.with_name("simple-irc.new").exists())
        self.assertFalse(self.place.with_name("simple-irc.old").exists())

        # simple-irc-uninstall removes it, and keeps the settings.
        result = self.run_script(script=self.home / ".local" / "bin" / "simple-irc-uninstall")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("is removed", result.stdout)
        self.assertFalse(self.place.exists())
        self.assertFalse(command.is_symlink())
        self.assertFalse((self.home / ".local/share/applications/simple-irc.desktop").exists())
        self.assertTrue((self.settings / "settings.json").is_file())

    def test_portable_settings_beside_the_program_are_kept(self):
        self.run_script()
        (self.place / "portable.txt").write_text("")
        (self.place / "SimpleIRC-data").mkdir()
        (self.place / "SimpleIRC-data" / "settings.json").write_text("mine")
        self.run_script()  # an update
        self.assertTrue((self.place / "portable.txt").is_file())
        self.assertEqual((self.place / "SimpleIRC-data" / "settings.json").read_text(), "mine")
        result = self.run_script("--uninstall")
        self.assertIn("portable settings are kept", result.stdout)
        self.assertEqual([path.name for path in self.place.iterdir()], ["SimpleIRC-data"])
        self.assertEqual((self.place / "SimpleIRC-data" / "settings.json").read_text(), "mine")

    def test_uninstall_leaves_someone_elses_command_alone(self):
        self.run_script()
        command = self.home / ".local" / "bin" / "simple-irc"
        command.unlink()
        command.write_text("someone else's")
        self.run_script("--uninstall")
        self.assertEqual(command.read_text(), "someone else's")

    def test_says_where_the_command_is_when_the_terminal_does_not_look_there(self):
        result = self.run_script()
        self.assertIn("type " + str(self.home / ".local" / "bin" / "simple-irc"), result.stdout)

    def test_refuses_without_the_program_beside_it(self):
        shutil.rmtree(self.unpacked / "SimpleIRC")
        result = self.run_script()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unpack the whole download", result.stdout)
        self.assertFalse(self.place.exists())

    def test_refuses_sudo(self):
        if os.geteuid() != 0:  # pyright: ignore[reportAttributeAccessIssue]
            fake = self.folder / "bin"
            fake.mkdir()
            (fake / "id").write_text("#!/bin/sh\necho 0\n")
            (fake / "id").chmod(0o755)
            path = f"{fake}:{os.environ.get('PATH', '/usr/bin:/bin')}"
        else:
            path = os.environ.get("PATH", "/usr/bin:/bin")
        result = subprocess.run(
            [str(SH), str(self.unpacked / "install.sh")],
            env={"HOME": str(self.home), "PATH": path},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("without sudo", result.stdout)
        self.assertFalse(self.place.exists())


if __name__ == "__main__":
    unittest.main()
