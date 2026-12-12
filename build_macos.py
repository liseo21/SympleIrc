"""Build the macOS application with `uv run --group bundle python build_macos.py`."""

import plistlib
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path

from simple_irc.app_info import VERSION

ROOT = Path(__file__).resolve().parent


def main() -> None:
    if sys.platform != "darwin":
        raise SystemExit("Build the macOS bundle on a Mac.")
    spec = find_spec("prism")
    if spec is None or spec.origin is None:
        raise SystemExit("Install Prism with uv before building.")
    native = Path(spec.origin).parent / "_native"
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller",
            "--clean", "--noconfirm", "--windowed", "--name", "SimpleIRC",
            "--osx-bundle-identifier", "org.simpleirc.client",
            "--collect-all", "prism", "--hidden-import", "_cffi_backend",
            "--add-binary", f"{native / '_prism_cffi.abi3.so'}:prism/_native",
            "--add-binary", f"{native / 'libprism.dylib'}:prism/_native",
            "--hidden-import", "keyring.backends.macOS",
            "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"),
            "--specpath", str(ROOT / "build"), str(ROOT / "main.py"),
        ],
        check=True,
        cwd=ROOT,
    )
    bundle = ROOT / "dist" / "SimpleIRC.app"

    info = bundle / "Contents" / "Info.plist"
    with info.open("rb") as file:
        metadata = plistlib.load(file)
    metadata["CFBundleShortVersionString"] = VERSION
    metadata["CFBundleVersion"] = VERSION
    metadata["NSAppleEventsUsageDescription"] = (
        "SimpleIRC reads and controls Apple Music when you use media commands."
    )
    with info.open("wb") as file:
        plistlib.dump(metadata, file)
    subprocess.run(["codesign", "--force", "--sign", "-", str(bundle)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
    subprocess.run([str(bundle / "Contents/MacOS/SimpleIRC"), "--check"], check=True)


if __name__ == "__main__":
    main()
