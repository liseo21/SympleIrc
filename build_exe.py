"""Build the release: SimpleIRC.exe, a single file that runs without Python
installed, in a folder with the guide, the licences and the release notes, and
a zip of that folder. From this folder, type:

    .venv\\Scripts\\python build_exe.py

It needs PyInstaller (python -m pip install pyinstaller). When it is done:

    dist\\SimpleIRC-1.5\\        SimpleIRC.exe, USER-GUIDE.txt, RELEASE-NOTES.txt,
                               LICENSE.txt, THIRD-PARTY-NOTICES.txt, licenses\\
    dist\\SimpleIRC-1.5.zip     the same, zipped, to share

Before it finishes, it starts the new SimpleIRC.exe with --check (no window
opens) to make sure the program inside can load wxPython, the speech library
and secure connections."""

from __future__ import annotations

import importlib.metadata
import importlib.util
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
    print("Built", RELEASE, "and", archive)


if __name__ == "__main__":
    main()
