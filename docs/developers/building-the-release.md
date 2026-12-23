# BUILDING THE RELEASE

    .venv\Scripts\python -m pip install --require-hashes -r requirements-build.txt    once
    winget install JRSoftware.InnoSetup               once, for the installers
    .venv\Scripts\python build_exe.py                  makes dist\SimpleIRC-3.2, its zip,
                                                      SimpleIRC-9.13-setup.exe, and
                                                      SimpleIRC-9.77-portable-setup.exe
It tests the new SimpleIRC.exe before it finishes. Without Inno Setup it makes
only the folder and the zip. Put both installers on the release: /update in a portable
copy on Windows looks for the portable one (release 9.77).

Both the Windows and Linux builds put the licence of everything inside in the licenses
folder, Python's included, and stop if Python's or a Debian library's is missing. A new
package also needs its name in PACKAGES in build_exe.py, and a part in
THIRD-PARTY-NOTICES.md. Licences of software inside other packages are kept in
third-party-licences; its README.md says when to look at them again.

Stable versions are ordinary GitHub releases. A development version is numbered
between them, such as 9.41.3, and is a GitHub pre-release with its own tag, such as
`v9.41.3`, holding the same files as a stable release. Always mark it as a
pre-release, or everyone would be told about it as the newest stable version. The
next stable version must have a higher number, such as 9.42 after 9.41.3.

Never delete a published release to replace it: GitHub does not let a tag be used
again (the repository's releases are immutable). Give the new one a new number. The
program looks through GitHub's list of releases for the newest development version.

After every push to main and every published release, bring open pull requests up
to date (`--check` only says what it would do):

    .venv\Scripts\python update_prs.py
On an Apple Silicon Mac with Rosetta and Xcode Command Line Tools, prepare a
release for both Mac architectures from a signed-in desktop session:

    .venv/bin/python build_macos.py --arm64-python .venv/bin/python --x86-64-python .venv-intel/bin/python

Use separate Python environments for arm64 and x86_64. Install the project and
PyInstaller in each, and install the project's `dev` dependency group in the
arm64 environment. The script verifies both Python architectures, runs
`check.py`, then builds and runs `--check` on each app. After both pass, it
creates `dist/SimpleIRC-<version>-macOS-release/` with the two ZIPs,
`latest-version.txt`, and `SimpleIRC-<version>-checksums.txt`. An existing
release folder is preserved. Run `python build_macos.py` without options to
build only for the architecture of the selected Python.

For the Intel environment, PyPI's `cryptography==51.0.1` has no macOS x86_64
wheel. Build it from source with Rust's `x86_64-apple-darwin` target and an
x86_64 OpenSSL build. To link OpenSSL into the wheel, configure OpenSSL with
`darwin64-x86_64-cc no-shared no-module` and set `OPENSSL_DIR` and
`OPENSSL_STATIC=1` when installing into the Intel Python environment. Set
`MACOSX_DEPLOYMENT_TARGET=11.0` for both builds. On Apple Silicon, invoke the
Xcode tools as arm64 when the build runs them under Rosetta.

On Windows, macOS or Linux with Docker running, build the Linux release:

    .venv\Scripts\python build_linux.py              makes dist\SimpleIRC-9.51-linux-x86_64.tar.gz
    .venv\Scripts\python build_linux.py --arm        makes dist\SimpleIRC-9.51-linux-aarch64.tar.gz (9.57)

The ARM build uses the ARM copy of the same Debian. On an Intel or AMD computer Docker
imitates the ARM processor, so its first build takes a few hours.

It builds inside Debian 12 (tools/linux-build/Dockerfile), with the packages and
checksums in requirements-build.txt, so the result runs on most Linuxes from 2023 on.
The first build makes that Debian and builds wxPython, taking 20 to 40 minutes. It
runs the new program with `--check` on a hidden screen, and adds the archive's line to
`SimpleIRC-<version>-checksums.txt`, keeping the Windows lines, in either order.
Upload the archive with the Windows files.

For a macOS release,
upload the version file, the checksums, and the architecture-specific archives
together to a release on arfy8820's GitHub page (arfy8820/SympleIrc). Copies on macOS look
there for new versions. Windows and Linux copies look at liseo21/SympleIrc.

Update installation requires a writable app location. Copies run from source
or with `portable.txt` can download a verified archive for manual installation.
Local builds are ad hoc signed. Sign and notarize a build for public
distribution.


requirements-build.txt is the Windows and Linux release build lockfile: the exact version and checksum of every
package in the build. pip refuses any file that differs, and build_exe.py stops
if a different version is installed. To change a version, edit
requirements-build.in, make the lock file again, and test:

    .venv\Scripts\python -m piptools compile --strip-extras --generate-hashes --allow-unsafe -o requirements-build.txt requirements-build.in
