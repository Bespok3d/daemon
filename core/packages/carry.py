# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Carry what the installed version holds into the staged copy of the new one.

The new version's own files come from its package. Everything else in the installed folder comes
along: the settings, the stock originals, the wiring record, the data the plugin saved, its venv,
and the signed files a partial package left out because the printer already holds them. What the
installed version shipped or wrote and the new one no longer lists stays behind, so an update does
not keep a file the new version dropped.

Files are carried as hard links: the flash is small, and a file the installed version's running
service writes in place stays one file under both names. The carry runs again just before the swap
for what that service made or replaced in the meantime: a file it replaced by writing a new one
under the same name is linked again, so the swap does not bring back the old content.

The files the daemon itself rewrites in place while it installs (the settings, the wiring record,
the stock originals and the link backups) are copied instead: the installed version is kept until
the update has worked, and a failed update puts it back exactly as it was.
"""

import os
import shutil
import stat
from pathlib import Path

from .baseline import STOCK_COPIES_DIR
from .blank_record import UNTOUCHED_BLANKS_FILE
from .manifest import readable_manifest
from .members import declared_paths
from .template_copies import copy_carried_templates
from .user_vars import USER_VARS_FILE
from .version_files import files_of_version
from .wiring_record import LINK_BACKUPS_DIR, WIRING_RECORD

COMPILED_CACHE_DIR = "__pycache__"
_REWRITTEN_FILES = frozenset({USER_VARS_FILE, UNTOUCHED_BLANKS_FILE, WIRING_RECORD})
_REWRITTEN_FOLDERS = frozenset({STOCK_COPIES_DIR, LINK_BACKUPS_DIR})


def left_behind(plugin_dir: Path, new_manifest: dict) -> set[str]:
    """What the installed version put in its folder that the new version does not list. An
    installed manifest that cannot be read names nothing, so everything is carried."""
    installed = readable_manifest(plugin_dir)
    if installed is None:
        return set()
    return files_of_version(plugin_dir, installed) - declared_paths(new_manifest.get("files", []))


def carry_installed_state(
    plugin_dir: Path, staged_dir: Path, not_carried: set[str], template_sources: frozenset[str],
) -> None:
    """Hard-link into the staged copy every entry of the installed folder except the ones not
    carried: what the package shipped and what the installed version left behind. An entry carried
    before and replaced in the installed folder since is linked again. A carried template source
    is copied, not linked (`template_copies.py`)."""
    not_linked = not_carried | template_sources
    try:
        for folder, subfolders, files, folder_fd in os.fwalk(plugin_dir, follow_symlinks=False):
            relative = os.path.relpath(folder, plugin_dir)
            staged_folder = staged_dir / relative
            # A link to a folder is listed among the folders: it is carried as a link, not entered.
            folder_links = [name for name in subfolders if not _is_real_folder(name, folder_fd)]
            real_folders = [name for name in subfolders
                            if name not in folder_links and name != COMPILED_CACHE_DIR]
            _make_missing_folders(staged_folder, real_folders)
            subfolders[:] = _folders_to_enter(staged_folder, real_folders)
            _link_entries(staged_folder, relative, [*files, *folder_links], folder_fd, not_linked)
        copy_carried_templates(plugin_dir, staged_dir, template_sources - not_carried)
    except OSError as refused:
        raise ValueError(f"the installed version's files could not be kept: {refused}") from refused


def _make_missing_folders(staged_folder: Path, folder_names: list[str]) -> None:
    for name in [name for name in folder_names if not os.path.lexists(staged_folder / name)]:
        (staged_folder / name).mkdir()


def _folders_to_enter(staged_folder: Path, folder_names: list[str]) -> list[str]:
    """A folder the new package put a file in the place of is not entered: the package wins."""
    return [name for name in folder_names if _is_staged_folder(staged_folder / name)]


def _link_entries(
    staged_folder: Path, relative: str, entries: list[str], folder_fd: int, not_linked: set[str],
) -> None:
    carried = [name for name in entries
               if os.path.normpath(os.path.join(relative, name)) not in not_linked]
    for name in carried:
        _carry_again_if_stale(name, staged_folder / name, os.path.join(relative, name), folder_fd)


def _carry_again_if_stale(
    name: str, staged_path: Path, relative_path: str, folder_fd: int,
) -> None:
    if not os.path.lexists(staged_path):
        _carry_entry(name, staged_path, relative_path, folder_fd)
        return
    if _replaced_since_carried(name, staged_path, relative_path, folder_fd):
        staged_path.unlink()
        _carry_entry(name, staged_path, relative_path, folder_fd)


def _replaced_since_carried(
    name: str, staged_path: Path, relative_path: str, folder_fd: int,
) -> bool:
    """A carried link no longer shares the installed entry's file. The daemon's own copies are made
    once, and nothing else rewrites them while it installs."""
    if _rewritten_in_place(relative_path) or _is_staged_folder(staged_path):
        return False
    installed = os.stat(name, dir_fd=folder_fd, follow_symlinks=False)
    return staged_path.lstat().st_ino != installed.st_ino


def _carry_entry(name: str, staged_path: Path, relative_path: str, folder_fd: int) -> None:
    if _rewritten_in_place(relative_path) and _is_regular_file(name, folder_fd):
        _copy_entry(name, staged_path, folder_fd)
        return
    os.link(name, staged_path, src_dir_fd=folder_fd, follow_symlinks=False)


def _rewritten_in_place(relative_path: str) -> bool:
    parts = Path(os.path.normpath(relative_path)).parts
    return (len(parts) == 1 and parts[0] in _REWRITTEN_FILES) or parts[0] in _REWRITTEN_FOLDERS


def _copy_entry(name: str, staged_path: Path, folder_fd: int) -> None:
    source_fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=folder_fd)
    with os.fdopen(source_fd, "rb") as source, staged_path.open("xb") as copy:
        shutil.copyfileobj(source, copy)
        os.fchmod(copy.fileno(), stat.S_IMODE(os.fstat(source_fd).st_mode))


def _is_regular_file(name: str, folder_fd: int) -> bool:
    return stat.S_ISREG(os.stat(name, dir_fd=folder_fd, follow_symlinks=False).st_mode)


def _is_real_folder(name: str, folder_fd: int) -> bool:
    return stat.S_ISDIR(os.stat(name, dir_fd=folder_fd, follow_symlinks=False).st_mode)


def _is_staged_folder(staged_path: Path) -> bool:
    return staged_path.is_dir() and not staged_path.is_symlink()
