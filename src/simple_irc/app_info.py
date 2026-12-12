"""The version number and window title. Change the version in one place only."""

VERSION = "9.1"  # release 1.0 came after the 44 test versions (see CHANGELOG.md)
TITLE = f"Simple IRC Client version {VERSION}"

# The update check (ui/update_check.py). UPDATE_ADDRESS is an https address whose
# whole text is the latest version number, such as 2.1; UPDATE_PAGE, if any, is
# where people get it, and is only said. Until UPDATE_ADDRESS is filled in, the
# update check is not offered. Since release 3.1 it asks GitHub: every release
# there carries latest-version.txt (build_exe.py makes it), and GitHub hands out
# the one from the newest release.
UPDATE_ADDRESS = "https://github.com/arfy8820/SimpleIrc/releases/latest/download/latest-version.txt"
UPDATE_PAGE = "https://github.com/arfy8820/SimpleIrc/releases/latest"
 