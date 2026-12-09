"""Build the release: SimpleIRC.exe, a single file that runs without Python
installed, in a folder with the guide, the licences and the release notes, a
zip of that folder, and an installer. From this folder, type:

    .venv\\Scripts\\python build_exe.py

It needs PyInstaller (python -m pip install pyinstaller), and Inno Setup 6 for
the installer (winget install JRSoftware.InnoSetup); without Inno Setup it
still makes the folder and the zip. When it is done:

    dist\\SimpleIRC-3.14\\        SimpleIRC.exe, USER-GUIDE.txt, RELEASE-NOTES.txt,
                               LICENSE.txt, THIRD-PARTY-NOTICES.txt, licenses\\
    dist\\SimpleIRC-3.14.zip     the same, zipped, to run without installing
    dist\\SimpleIRC-3.14-setup.exe   the installer (installer.iss)
    dist\\latest-version.txt   just the version number: put it on the GitHub
                               release too, for the update check to find
    dist\\SimpleIRC-3.14-checksums.txt   the SHA-256 checksum of the zip and the
                               installer (since release 3.3): put it on the release
                               too, so people can check what they downloaded

Before it finishes, it starts the new SimpleIRC.exe with --check (no window
opens) to make sure the program inside can load wxPython, the speech library
and secure connections."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "src"))

from simple_irc.app_info import VERSION  # noqa: E402

NAME = "SimpleIRC"
RELEASE = HERE / "dist" / f"{NAME}-{VERSION}"
DOCUMENTS = ("USER-GUIDE.txt", "RELEASE-NOTES.txt", "LICENSE.txt", "THIRD-PARTY-NOTICES.txt")
PACKAGES = ("wxPython", "prismatoid", "cffi", "pycparser", "pyinstaller")
INSTALLER_SCRIPT = HERE / "installer.iss"


def speech_module() -> Path:
    """The speech library's compiled part. PyInstaller leaves it out on its own,
    as the library finds it by itself, so it is named in build()."""
    spec = importlib.util.find_spec("prism")
    if spec is None or spec.origin is None:
        raise SystemExit("The speech library (prismatoid) is not installed.")
    return Path(spec.origin).parent / "_native" / "_prism_cffi.pyd"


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
            "--paths",
            str(HERE / "src"),
            "--collect-all",
            "prism",  # the speech library loads its DLL itself, so name it
            "--add-binary",
            f"{speech_module()};prism/_native",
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


def copy_licences(folder: Path) -> None:
    """Each package's licence files, into licenses\\<package>."""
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


def check(exe: Path) -> None:
    result = subprocess.run([str(exe), "--check"], timeout=120)
    if result.returncode != 0:
        raise SystemExit(f"{exe.name} --check failed (exit code {result.returncode}).")
    print(f"{exe.name} --check passed.")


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


def make_installer(folder: Path) -> Path | None:
    """dist\\SimpleIRC-<version>-setup.exe from folder, or None without Inno Setup."""
    compiler = inno_setup()
    if compiler is None:
        print("Inno Setup is not installed, so no installer was made.")
        return None
    subprocess.run(
        [
            str(compiler),
            "/Q",
            f"/DAppVersion={VERSION}",
            f"/DSourceDir={folder}",
            f"/DOutputDir={folder.parent}",
            str(INSTALLER_SCRIPT),
        ],
        check=True,
    )
    setup = folder.parent / f"{NAME}-{VERSION}-setup.exe"
    if not setup.exists():
        raise SystemExit(f"Inno Setup did not make {setup.name}.")
    return setup


def write_latest_version(folder: Path) -> Path:
    """latest-version.txt: what the update check reads from the newest GitHub release."""
    path = folder / "latest-version.txt"
    path.write_text(VERSION + "\n", encoding="utf-8")
    return path


def write_checksums(files: list[Path]) -> Path:
    """SimpleIRC-<version>-checksums.txt beside the files (release 3.3): each file's
    SHA-256 checksum and name, as PowerShell's Get-FileHash says it, one to a line."""
    path = files[0].parent / f"SimpleIRC-{VERSION}-checksums.txt"
    lines = [f"{hashlib.sha256(file.read_bytes()).hexdigest().upper()}  {file.name}\n" for file in files]
    path.write_text("".join(lines), encoding="utf-8")
    return path


def main() -> None:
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
    setup = make_installer(RELEASE)
    write_latest_version(RELEASE.parent)
    sums = write_checksums([Path(archive), *([Path(setup)] if setup else [])])
    print(sums.read_text(encoding="utf-8"), end="")
    print("Built", RELEASE, "and", archive, *(["and", setup] if setup else []))


if __name__ == "__main__":
    main()
