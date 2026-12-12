# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writing a package's members onto the printer, and taking a first install that failed back off.

A .b3 is untrusted input from the internet. Its size checks all read what the archive DECLARES, so
a member whose compressed stream disagrees with its declaration only fails once it is being
written, and the flash can fill up mid-write regardless of what the package declared. A package is
written into its staged copy (`staging.py`), so a write that stops part way drops only that copy.
"""

import os
import shutil
import stat
import zipfile
from pathlib import Path


def discard_if_first_install(plugin_dir: Path, replacing_an_install: bool) -> None:
    """Take a failed FIRST install back off the printer, once it has been switched off.

    A first install that failed was never an install. Left on disk it is reported as a plugin at
    its version with a deactivated marker, which reads as a plugin the printer has and could switch
    back on. There is nothing to switch back on: it never applied, and reactivating it only fails
    the same way again.

    Its kept originals go with it. Switching the plugin off wrote them back over every file it
    patched first, so by the time this runs those files are already what they were before the
    plugin arrived and no copy of them is owed to the printer.

    A version that replaced one already on the printer keeps its whole directory: that copy of the
    older version is the only way back to stock, and the user still has a working plugin to switch
    back on."""
    if replacing_an_install:
        return
    shutil.rmtree(plugin_dir, ignore_errors=True)


def write_members(package_zip: zipfile.ZipFile, plugin_dir: Path, members: list[str]) -> None:
    # Unlink an existing file before extracting over it. Overwriting a running binary in place fails
    # with ETXTBSY ("Text file busy"); unlinking keeps the running process's inode and writes a new
    # file, so a reinstall or version switch can replace a binary that is currently executing. The
    # delete runs as root, which is why the caller refuses an escaping member before the plugin dir
    # is ever created.
    for name in members:
        _unlink_what_is_in_the_way(plugin_dir / name)
        package_zip.extract(name, plugin_dir)


def entry_the_write_unlinks(member_path: Path) -> os.stat_result | None:
    """What sits at a member's path and goes before the member is written there: anything but a
    folder, a fifo included, since the write opens the path to fill it and a fifo would hang the
    root daemon on that open until something reads it. None when nothing is in the way, and when
    the disk cannot even look the path up: the write then fails on that same path, and that failure
    is what reports the package that did not unpack."""
    try:
        on_disk = member_path.lstat()
    except OSError:
        return None
    return None if stat.S_ISDIR(on_disk.st_mode) else on_disk


def _unlink_what_is_in_the_way(member_path: Path) -> None:
    if entry_the_write_unlinks(member_path) is not None:
        member_path.unlink()
