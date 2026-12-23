# Simple IRC Client. Copyright (c) 2026 SympleIRC. MIT licence: see LICENSE.md.
# SPDX-License-Identifier: MIT

"""Build the release: SimpleIRC.exe, a single file that runs without Python
installed, in a folder with the guide, the licences and the release notes, a
zip of that folder, and two installers. From this folder, type:

    .venv\\Scripts\\python build_exe.py

It needs exactly the packages in requirements-build.txt, a lock file with
checksums (release 9.14), installed once with:

    .venv\\Scripts\\python -m pip install --require-hashes -r requirements-build.txt

It stops at once if a different version of any of them is installed. It also
needs Inno Setup 6 for the installers (winget install JRSoftware.InnoSetup);
without Inno Setup it still makes the folder and the zip. When it is done:
    dist\\SimpleIRC-3.14\\        SimpleIRC.exe, USER-GUIDE.md, RELEASE-NOTES.md,
                               LICENSE.md, THIRD-PARTY-NOTICES.md, licenses\\
    dist\\SimpleIRC-3.14.zip     the same, zipped, to run without installing
    dist\\SimpleIRC-3.14-setup.exe   the installer (installer.iss)
    dist\\SimpleIRC-3.14-portable-setup.exe   the portable installer (since release 9.77,
                               installer-portable.iss), for a USB stick
    dist\\latest-version.txt   just the version number: put it on the GitHub
                               release too, for the update check to find
    dist\\SimpleIRC-3.14-checksums.txt   the SHA-256 checksum of the zip and the
                               installers (since release 3.3): put it on the release
                               too, so people can check what they downloaded

Before it finishes, it starts the new SimpleIRC.exe with --check (no window
opens) to make sure the program inside can load wxPython, the speech library
and secure connections."""

from __future__ import annotations

import ctypes
import hashlib
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))

from simple_irc.app_info import VERSION  # noqa: E402

NAME = "SimpleIRC"
RELEASE = HERE / "dist" / f"{NAME}-{VERSION}"
DOCUMENTS = (
    "USER-GUIDE.md",
    "RELEASE-NOTES.md",
    "LICENSE.md",
    "THIRD-PARTY-NOTICES.md",
)  # Markdown since 9.13
# typing_extensions goes in only when it is installed, as on Windows (release 9.75).
PACKAGES = (
    "wxPython",
    "prismatoid",
    "cryptography",
    "python-socks",
    "cffi",
    "pycparser",
    "typing_extensions",
    "pyinstaller",
)
# Licences of software inside Python, wxPython and cryptography, which their own licence files
# leave out (release 9.75). README.md there says which versions they are from.
MORE_LICENCES = HERE / "third-party-licences"
INSTALLERS = {  # each one's Inno Setup script, and how its file name ends
    HERE / "installer.iss": "setup",
    HERE / "installer-portable.iss": "portable-setup",  # release 9.77
}
ICON = HERE / "src" / "simple_irc" / "ui" / "simple_irc.ico"  # release 9.68.2
# Release 9.68.2: tells Windows the program draws its own text at the screen's scale. Without
# it, Windows stretches the window on a screen set larger than 100%, and it looks blurry.
MANIFEST = HERE / "SimpleIRC.manifest"


def speech_module() -> Path:
    """The speech library's compiled part. PyInstaller leaves it out on its own,
    as the library finds it by itself, so it is named in build()."""
    spec = importlib.util.find_spec("prism")
    if spec is None or spec.origin is None:
        raise SystemExit("The speech library (prismatoid) is not installed.")
    return Path(spec.origin).parent / "_native" / "_prism_cffi.pyd"


def threads_dll() -> Path:
    """python3t.dll, which the cryptography package needs since Python 3.15. PyInstaller looks for
    it only in Python's main folder. Python's own installer, which GitHub uses, puts it in the
    folder abi3t-compat there, so it is named in build(). That one is looked for first, as Python
    does: one in the main folder can belong to another kind of Python."""
    main_folder = Path(sys.base_prefix)
    for place in (main_folder / "abi3t-compat", main_folder):
        if (place / "python3t.dll").is_file():
            return place / "python3t.dll"
    raise SystemExit(f"Not built: python3t.dll was not found in {main_folder}.")


def build() -> Path:
    """Runs PyInstaller. Returns the path of the exe it made."""
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",  # no black console window behind the program
            "--name",
            NAME,
            "--icon",
            str(ICON),
            "--add-data",
            f"{ICON};simple_irc/ui",  # for the window and the tray
            "--manifest",
            str(MANIFEST),
            "--paths",
            str(HERE / "src"),
            "--collect-all",
            "prism",  # the speech library loads its DLL itself, so name it
            "--add-binary",
            f"{speech_module()};prism/_native",
            "--add-binary",
            f"{threads_dll()};.",
            "--hidden-import",
            "_cffi_backend",  # what the speech library's compiled part needs
            "--distpath",
            str(HERE / "dist"),
            "--workpath",
            str(HERE / "build"),
            "--specpath",
            str(HERE / "build"),
            str(HERE / "main.py"),
        ],
        check=True,
    )
    return HERE / "dist" / f"{NAME}.exe"


def python_licence() -> Path:
    """Python's own licence, which must go wherever Python does (release 9.75). On Windows it is
    in Python's main folder; elsewhere it is beside the standard library."""
    places = (Path(sys.base_prefix), Path(sysconfig.get_path("stdlib")))
    for place in places:
        if (place / "LICENSE.txt").is_file():
            return place / "LICENSE.txt"
    raise SystemExit("Python's LICENSE.txt was not found in " + " or ".join(map(str, places)) + ".")


def copy_licences(folder: Path) -> None:
    """Python's licence, into licenses\\Python, each package's, into licenses\\<package>, and
    those of the software inside them, from MORE_LICENCES."""
    for source in sorted(MORE_LICENCES.glob("*/*")):
        target = folder / source.relative_to(MORE_LICENCES)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    (folder / "Python").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(python_licence(), folder / "Python" / "LICENSE.txt")
    for package in PACKAGES:
        try:
            files = importlib.metadata.files(package) or []
        except importlib.metadata.PackageNotFoundError:
            continue
        for file in files:
            parts = Path(str(file)).parts
            if parts and parts[0].endswith(".dist-info") and "licenses" in parts:
                target = folder / package / Path(*parts[parts.index("licenses") + 1 :])
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(str(file.locate())), target)


def windows_of(exe: Path) -> list[str]:
    """The title and text of every window the program at exe has open, such as an error box."""
    if sys.platform != "win32":
        return []
    user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_uint32] + [ctypes.c_void_p] * 2
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
    user.SendMessageTimeoutW.argtypes += [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
    each = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_ssize_t)
    user.EnumWindows.argtypes = [each, ctypes.c_ssize_t]
    user.EnumChildWindows.argtypes = [ctypes.c_void_p, each, ctypes.c_ssize_t]
    found: list[str] = []

    def add_text(window: int, _extra: int) -> int:
        text = ctypes.create_unicode_buffer(8192)
        # WM_GETTEXT, given up after a second if the window does not answer
        user.SendMessageTimeoutW(window, 0x000D, len(text), text, 2, 1000, None)
        if text.value.strip():
            found.append(text.value.strip())
        return 1

    def look(window: int, _extra: int) -> int:
        number = ctypes.c_uint32()
        user.GetWindowThreadProcessId(window, ctypes.byref(number))
        process = kernel.OpenProcess(0x1000, 0, number.value)  # may only ask its name
        if process and user.IsWindowVisible(ctypes.c_void_p(window)):
            path, size = ctypes.create_unicode_buffer(32768), ctypes.c_uint32(32768)
            kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size))
            if path.value.lower() == str(exe.resolve()).lower():
                add_text(window, 0)
                user.EnumChildWindows(window, each(add_text), 0)
        if process:
            kernel.CloseHandle(process)
        return 1

    user.EnumWindows(each(look), 0)
    return found


def check(exe: Path) -> None:
    """Starts the new program with --check. If it gets stuck, this says where: the windows it
    has open, and what Python in it was doing (main.py writes that)."""
    with tempfile.TemporaryDirectory(prefix="simpleirc-check-", ignore_cleanup_errors=True) as folder:
        report = Path(folder) / "report.txt"
        program = subprocess.Popen(
            [str(exe), "--check"], env={**os.environ, "SIMPLE_IRC_CHECK_REPORT": str(report)}
        )
        try:
            code = program.wait(timeout=120)
        except subprocess.TimeoutExpired:
            print(f"{exe.name} --check did not finish. Its windows:")
            print("\n".join(windows_of(exe)) or "none")
            stop(program)
            code = None
        said = report.read_text(encoding="utf-8", errors="replace") if report.is_file() else ""
    if code != 0:
        print("What it wrote:\n" + (said or "nothing: Python in it never started."))
        why = "did not finish in 2 minutes" if code is None else f"failed (exit code {code})"
        raise SystemExit(f"{exe.name} --check {why}.")
    print(f"{exe.name} --check passed. What it wrote:\n{said}")


def stop(program: subprocess.Popen[bytes]) -> None:
    """Stops the program. SimpleIRC.exe starts itself a second time, so that one too."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(program.pid)], check=False)
    program.kill()
    program.wait()


def inno_setup() -> Path | None:
    """Inno Setup's compiler, ISCC.exe, wherever winget or its own installer put it."""
    places = [
        Path(os.environ.get(base, "")) / "Inno Setup 6" / "ISCC.exe"
        for base in ("ProgramFiles(x86)", "ProgramFiles")
        if os.environ.get(base)
    ]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        places.append(Path(local) / "Programs" / "Inno Setup 6" / "ISCC.exe")
    found = shutil.which("ISCC")
    return Path(found) if found else next((place for place in places if place.exists()), None)


def make_installers(folder: Path) -> list[Path]:
    """dist\\SimpleIRC-<version>-setup.exe and the portable one from folder, or none
    without Inno Setup."""
    compiler = inno_setup()
    if compiler is None:
        print("Inno Setup is not installed, so no installers were made.")
        return []
    made = []
    for script, ending in INSTALLERS.items():
        subprocess.run(
            [
                str(compiler),
                "/Q",
                f"/DAppVersion={VERSION}",
                f"/DSourceDir={folder}",
                f"/DOutputDir={folder.parent}",
                str(script),
            ],
            check=True,
        )
        setup = folder.parent / f"{NAME}-{VERSION}-{ending}.exe"
        if not setup.exists():
            raise SystemExit(f"Inno Setup did not make {setup.name}.")
        made.append(setup)
    return made


def write_latest_version(folder: Path) -> Path:
    """latest-version.txt: what the update check reads from the newest GitHub release."""
    path = folder / "latest-version.txt"
    path.write_text(VERSION + "\n", encoding="utf-8")
    return path


def write_checksums(files: list[Path]) -> Path:
    """SimpleIRC-<version>-checksums.txt beside the files (release 3.3): each file's
    SHA-256 checksum and name, as PowerShell's Get-FileHash says it, one to a line.
    Lines already there for other files still beside it are kept (release 9.51), so the
    Windows and Linux builds can each add theirs, in either order."""
    path = files[0].parent / f"SimpleIRC-{VERSION}-checksums.txt"
    names = {file.name for file in files}
    kept = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] not in names and (path.parent / parts[1]).is_file():
                kept.append(line + "\n")
    lines = [f"{hashlib.sha256(file.read_bytes()).hexdigest().upper()}  {file.name}\n" for file in files]
    path.write_text("".join(kept + lines), encoding="utf-8")
    return path


def locked_versions(lock: Path = HERE / "requirements-build.txt") -> dict[str, str]:
    """The exact version of each package in the lock file, by name."""
    versions = {}
    for line in lock.read_text(encoding="utf-8").splitlines():
        name, equals, rest = line.partition("==")
        if equals and not line.startswith((" ", "#")):
            versions[name.strip()] = rest.split()[0]
    return versions


def check_locked() -> None:
    """Stop before building if any package differs from the lock file."""
    wrong = []
    for name, wanted in locked_versions().items():
        try:
            have = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            have = "not installed"
        if have != wanted:
            wrong.append(f"{name}: {have}, but the lock file says {wanted}")
    if wrong:
        raise SystemExit(
            "Not built: the installed packages differ from requirements-build.txt.\n"
            + "\n".join(wrong)
            + "\nInstall the locked ones with:\n"
            "    .venv\\Scripts\\python -m pip install --require-hashes -r requirements-build.txt"
        )


def main() -> None:
    check_locked()
    exe = build()
    if RELEASE.exists():
        shutil.rmtree(RELEASE)
    RELEASE.mkdir(parents=True)
    shutil.move(str(exe), RELEASE / exe.name)
    for name in DOCUMENTS:
        shutil.copyfile(HERE / name, RELEASE / name)
    copy_licences(RELEASE / "licenses")
    check(RELEASE / exe.name)
    archive = shutil.make_archive(str(RELEASE), "zip", RELEASE.parent, RELEASE.name)
    setups = make_installers(RELEASE)
    write_latest_version(RELEASE.parent)
    sums = write_checksums([Path(archive), *setups])
    print(sums.read_text(encoding="utf-8"), end="")
    print("Built", RELEASE, "and", *[Path(archive), *setups])


if __name__ == "__main__":
    main()
