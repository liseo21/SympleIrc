# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""Build the Linux release (release 9.51): a folder with SimpleIRC, a program that runs
without Python installed, and install.sh, packed into one .tar.gz. From this folder, on
Windows, macOS or Linux, with Docker running, type:

    .venv\\Scripts\\python build_linux.py      (or .venv/bin/python on macOS and Linux)

It builds inside Debian 12 (tools/linux-build/Dockerfile), so the result runs on most
Linuxes from 2023 on: a program built on an older Linux runs on newer ones. The first
build makes that Debian, with wxPython built from source, and takes 20 to 40 minutes;
later builds take a few minutes. It installs exactly the packages and checksums in
requirements-build.txt, the lock file the Windows build uses.

When it is done:
    dist\\SimpleIRC-9.51-linux-x86_64.tar.gz   to put on the GitHub release
    dist\\SimpleIRC-9.51-checksums.txt          its SHA-256 checksum is added, beside those
                                               of the Windows files, whichever is built first
    dist\\latest-version.txt

Before it finishes, it starts the new program with --check, on a hidden screen, to make
sure it can load wxPython, the speech library and secure connections.

Release 9.57: for ARM computers (a Raspberry Pi 4 or 5 with 64-bit Linux, and other
aarch64 machines), type:

    .venv\\Scripts\\python build_linux.py --arm

That makes dist\\SimpleIRC-<version>-linux-aarch64.tar.gz, in the ARM build of the same
Debian. On an Intel or AMD computer Docker imitates the ARM processor, so the first
build takes a few hours, and later ones longer than usual. Both downloads go in the same
checksums file, whichever is built first."""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

from build_exe import (
    DOCUMENTS,
    HERE,
    NAME,
    VERSION,
    check_locked,
    copy_licences,
    write_checksums,
    write_latest_version,
)

IMAGE = "simpleirc-linux-build"
# Docker's name for each kind of processor, and Linux's (release 9.57).
PLATFORMS = {"x86_64": "linux/amd64", "aarch64": "linux/arm64"}
TOOLS = HERE / "tools" / "linux-build"
VENV = PurePosixPath("/opt/venv")  # where the Dockerfile installs the lock file's packages


def release_name(machine: str = "") -> str:
    """Such as SimpleIRC-9.51-linux-x86_64."""
    return f"{NAME}-{VERSION}-linux-{machine or platform.machine()}"


def archive_name(machine: str = "") -> str:
    return release_name(machine) + ".tar.gz"


def docker() -> str:
    found = shutil.which("docker")
    if found is None:
        raise SystemExit("Docker is not installed, or not on the PATH. The Linux build runs inside it.")
    return found


def image(machine: str) -> str:
    """The image for this kind of processor: x86_64 keeps the name it always had."""
    return IMAGE if machine == "x86_64" else f"{IMAGE}-{machine}"


def build_image(machine: str = "x86_64") -> None:
    """The Debian to build in, made once and then reused while nothing in it changes."""
    with tempfile.TemporaryDirectory(prefix="simpleirc-linux-") as folder:
        context = Path(folder)
        shutil.copyfile(TOOLS / "Dockerfile", context / "Dockerfile")
        shutil.copyfile(HERE / "requirements-build.txt", context / "requirements-build.txt")
        subprocess.run(
            [docker(), "build", "--platform", PLATFORMS[machine], "-t", image(machine), str(context)],
            check=True,
        )


def build_in_container(dist: Path, machine: str = "x86_64") -> Path:
    """Runs this script inside the image, with the code read only. Returns the archive."""
    dist.mkdir(parents=True, exist_ok=True)
    # On Linux and macOS the files it makes are yours; Docker on Windows does that itself.
    user = ["--user", "builder"]
    with tempfile.TemporaryDirectory(prefix="simpleirc-user-") as folder:
        if sys.platform != "win32":
            uid, gid = os.getuid(), os.getgid()  # pyright: ignore[reportAttributeAccessIssue]
            # D-Bus, which check_program() starts, refuses a user the container has no name for.
            names = Path(folder) / "passwd"
            names.write_text(f"builder:x:{uid}:{gid}::/tmp:/bin/sh\n", encoding="utf-8")
            names.chmod(0o644)
            user = ["--user", f"{uid}:{gid}", "--volume", f"{names}:/etc/passwd:ro"]
        subprocess.run(
            [
                docker(),
                "run",
                "--rm",
                "--platform",
                PLATFORMS[machine],
                *user,
                "--env",
                "HOME=/tmp",
                "--env",
                "PYTHONDONTWRITEBYTECODE=1",
                "--volume",
                f"{HERE}:/src:ro",
                "--volume",
                f"{dist}:/out",
                image(machine),
                str(VENV / "bin" / "python"),
                "/src/build_linux.py",
                "--inside",
                "/out",
            ],
            check=True,
        )
    archive = dist / archive_name(machine)
    if not archive.is_file():
        raise SystemExit(f"The build in Docker made no {archive.name}.")
    return archive


def run_pyinstaller(work: Path) -> Path:
    """The SimpleIRC folder, made by PyInstaller from SimpleIRC-linux.spec."""
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            str(work / "dist"),
            "--workpath",
            str(work / "build"),
            str(HERE / "SimpleIRC-linux.spec"),
        ],
        check=True,
    )
    return work / "dist" / NAME


def strip_wx(program: Path) -> None:
    """wxPython built from source keeps its debugging information, over 200 MB of it.
    Only that is taken out, and only from wxPython's own files: the speech library's
    were already made smaller, and stripping them again could spoil them."""
    files = sorted((program / "_internal" / "wx").glob("*.so*"))
    subprocess.run(["strip", "--strip-debug", *map(str, files)], check=True)


def check_program(program: Path) -> None:
    """--check, on a hidden screen with a session bus of its own, as a desktop would have."""
    command = ["dbus-run-session", "--", "xvfb-run", "-a", str(program), "--check"]
    result = subprocess.run(command, timeout=180)
    if result.returncode != 0:
        raise SystemExit(f"{program.name} --check failed (exit code {result.returncode}).")
    print(f"{program.name} --check passed.")


# Libraries in the program that are not Debian's: Python's and each package's own, whose
# licences copy_licences() copies.
NOT_DEBIAN = re.compile(r"(libwx_|libprism\.|libpython|_cffi_backend\.).*")
# The prismatoid package brings copies of some libraries, renamed: libdbus-1-483264d9.so.3.19.13.
RENAMED = re.compile(r"(.+)-[0-9a-f]{8}(\.so\.\d+).*")
COMMON = re.compile(r"/usr/share/common-licenses/([\w.+-]*\w)")


def debian_package(library: str) -> str:
    """The Debian package a library belongs to, such as libgnutls30 for libgnutls.so.30."""
    renamed = RENAMED.fullmatch(library)
    pattern = "*/" + (f"{renamed[1]}{renamed[2]}*" if renamed else library)
    result = subprocess.run(["dpkg-query", "--search", pattern], capture_output=True, text=True)
    for line in result.stdout.splitlines():
        package, separator, _path = line.partition(": ")
        if separator and not package.startswith("diversion "):
            return package.split(",")[0].split(":")[0]
    raise SystemExit(f"Not built: no Debian package was found for {library}, so its licence is not known.")


def copy_debian_licences(
    program: Path, folder: Path, documents: Path = Path("/usr/share/doc"), root: Path = Path("/")
) -> None:
    """The copyright file of each Debian library packed into the program, into
    licenses/Debian/<package>, and the full licences those files name (release 9.75)."""
    libraries = sorted(path.name for path in (program / "_internal").glob("*.so*"))
    named: set[str] = set()
    for package in sorted({debian_package(name) for name in libraries if not NOT_DEBIAN.fullmatch(name)}):
        source = documents / package / "copyright"
        if not source.is_file():
            raise SystemExit(f"Not built: {source} is missing, so the licence of {package} is not known.")
        target = folder / package / "copyright"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        named.update(COMMON.findall(source.read_text(encoding="utf-8", errors="replace")))
    for name in sorted(named):
        licence = root / "usr/share/common-licenses" / name
        if licence.is_file():
            (folder / "common-licenses").mkdir(parents=True, exist_ok=True)
            shutil.copyfile(licence, folder / "common-licenses" / name)


def assemble(program: Path, release: Path) -> None:
    """The release folder: install.sh, the SimpleIRC folder, the documents and licences.
    The release notes also go beside the program itself, where /whatsnew reads them."""
    release.mkdir(parents=True)
    shutil.copytree(program, release / NAME, symlinks=True)
    shutil.copyfile(HERE / "RELEASE-NOTES.md", release / NAME / "RELEASE-NOTES.md")
    for name in DOCUMENTS:
        shutil.copyfile(HERE / name, release / name)
    copy_licences(release / "licenses")
    copy_debian_licences(program, release / "licenses" / "Debian")
    shutil.copyfile(TOOLS / "install.sh", release / "install.sh")
    (release / "install.sh").chmod(0o755)


def is_runnable(path: Path, member: tarfile.TarInfo) -> bool:
    return member.isdir() or path.name in ("install.sh", NAME) or ".so" in path.name


def pack(release: Path, archive: Path) -> Path:
    """release as archive, everyone's to read, the programs and folders runnable, and
    nobody named as its owner."""

    def tidy(member: tarfile.TarInfo) -> tarfile.TarInfo:
        member.uid = member.gid = 0
        member.uname = member.gname = ""
        if not member.issym():
            member.mode = 0o755 if is_runnable(Path(member.name), member) else 0o644
        return member

    partial = archive.with_name(archive.name + ".part")
    with tarfile.open(partial, "w:gz") as tar:
        tar.add(release, arcname=release.name, filter=tidy)
    partial.replace(archive)
    return archive


def inside(out: Path) -> None:
    """What runs in the container: build, check, assemble and pack, into out."""
    check_locked()
    with tempfile.TemporaryDirectory(prefix="simpleirc-build-") as folder:
        work = Path(folder)
        program = run_pyinstaller(work)
        strip_wx(program)
        check_program(program / NAME)
        release = work / release_name()
        assemble(program, release)
        archive = pack(release, out / archive_name())
    print("Packed", archive.name)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--inside", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--arm", action="store_true", help="build for ARM (aarch64) computers")
    args = parser.parse_args()
    if args.inside:
        if sys.platform != "linux":
            raise SystemExit("--inside is for the build inside Docker.")
        inside(args.inside)
        return
    machine = "aarch64" if args.arm else "x86_64"
    build_image(machine)
    dist = HERE / "dist"
    archive = build_in_container(dist, machine)
    sums = write_checksums([archive])
    write_latest_version(dist)
    print(sums.read_text(encoding="utf-8"), end="")
    print("Built", archive)


if __name__ == "__main__":
    main()
