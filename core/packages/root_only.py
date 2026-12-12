# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Boot scripts are root's alone: the script and every folder above it inside the plugin.

The printer runs a plugin's boot scripts as root at every boot. Whoever can change one, or the
folders it sits in (a folder's owner can rename the script away and put another in its place), runs
code as root at the next boot. The plugin itself runs as the runtime user, so that user must never
own any of them.

Every step works through open folder handles and refuses to follow a link, so a folder swapped for
a link between two steps is refused instead of followed out of the plugin.
"""

import os
import stat
from pathlib import Path, PurePosixPath

ROOT_ONLY_MODE = 0o755
FOLDER_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
SCRIPT_READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
SCRIPT_WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
NOT_A_PLAIN_PATH = "not a plain path inside the plugin"
NOT_A_REGULAR_FILE = "not a regular file"


def boot_script_chain(source: str) -> list[str]:
    """The paths, relative to the plugin folder, that must be root's for this script to be: the
    plugin folder itself, each folder down to the script, and the script."""
    parts = _plain_parts(source)
    return [str(PurePosixPath(".", *parts[:depth])) for depth in range(len(parts) + 1)]


def write_root_only(plugin_dir: Path, source: str, body: str) -> None:
    """Write a boot script as a new file nobody but root can change."""
    *folders, script = _plain_parts(source)
    plugin_dir.mkdir(parents=True, exist_ok=True)
    folder_fd = _sealed_folder(plugin_dir, folders, create=True)
    try:
        _unlink_if_there(script, folder_fd)
        script_fd = os.open(script, SCRIPT_WRITE_FLAGS, ROOT_ONLY_MODE, dir_fd=folder_fd)
    finally:
        os.close(folder_fd)
    try:
        _seal(script_fd)
        os.write(script_fd, body.encode())
    finally:
        os.close(script_fd)


def seal_root_only(plugin_dir: Path, source: str) -> None:
    """Give an existing file, a boot script or a daemon record, and the folders above it, back to
    root. A file that is not there yet is left to whatever writes it."""
    *folders, script = _plain_parts(source)
    try:
        folder_fd = _sealed_folder(plugin_dir, folders, create=False)
    except FileNotFoundError:
        return
    try:
        script_fd = os.open(script, SCRIPT_READ_FLAGS, dir_fd=folder_fd)
    except FileNotFoundError:
        return
    finally:
        os.close(folder_fd)
    try:
        _seal_regular_file(script_fd, script)
    finally:
        os.close(script_fd)


def _plain_parts(source: str) -> list[str]:
    parts = list(PurePosixPath(source).parts)
    if not parts or PurePosixPath(source).is_absolute() or ".." in parts:
        raise ValueError(f"{source}: {NOT_A_PLAIN_PATH}")
    return parts


def _sealed_folder(plugin_dir: Path, folders: list[str], create: bool) -> int:
    """An open handle on the script's folder, each folder on the way sealed as it is opened."""
    folder_fd = _sealed_open(os.open(plugin_dir, FOLDER_FLAGS))
    for folder in folders:
        folder_fd = _sealed_child(folder_fd, folder, create)
    return folder_fd


def _sealed_child(parent_fd: int, folder: str, create: bool) -> int:
    try:
        if create and not _exists_in(folder, parent_fd):
            os.mkdir(folder, ROOT_ONLY_MODE, dir_fd=parent_fd)
        child_fd = os.open(folder, FOLDER_FLAGS, dir_fd=parent_fd)
    finally:
        os.close(parent_fd)
    return _sealed_open(child_fd)


def _sealed_open(open_fd: int) -> int:
    """The handle sealed, or closed when it cannot be."""
    try:
        _seal(open_fd)
    except BaseException:
        os.close(open_fd)
        raise
    return open_fd


def _exists_in(name: str, folder_fd: int) -> bool:
    try:
        os.stat(name, dir_fd=folder_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _unlink_if_there(script: str, folder_fd: int) -> None:
    try:
        os.unlink(script, dir_fd=folder_fd)
    except FileNotFoundError:
        return


def _seal_regular_file(script_fd: int, script: str) -> None:
    if not stat.S_ISREG(os.fstat(script_fd).st_mode):
        raise ValueError(f"{script}: {NOT_A_REGULAR_FILE}")
    _seal(script_fd)


def _seal(open_fd: int) -> None:
    os.fchown(open_fd, os.geteuid(), os.getegid())
    os.fchmod(open_fd, ROOT_ONLY_MODE)
