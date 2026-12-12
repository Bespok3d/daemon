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
for what that service made in the meantime.
"""

import os
import stat
from pathlib import Path

from .manifest import readable_manifest
from .members import declared_paths
from .version_files import files_of_version

COMPILED_CACHE_DIR = "__pycache__"


def left_behind(plugin_dir: Path, new_manifest: dict) -> set[str]:
    """What the installed version put in its folder that the new version does not list. An
    installed manifest that cannot be read names nothing, so everything is carried."""
    installed = readable_manifest(plugin_dir)
    if installed is None:
        return set()
    return files_of_version(plugin_dir, installed) - declared_paths(new_manifest.get("files", []))


def carry_installed_state(plugin_dir: Path, staged_dir: Path, left_out: set[str]) -> None:
    """Hard-link into the staged copy every entry of the installed folder it does not already
    hold, except the ones left out."""
    try:
        for folder, subfolders, files, folder_fd in os.fwalk(plugin_dir, follow_symlinks=False):
            relative = os.path.relpath(folder, plugin_dir)
            staged_folder = staged_dir / relative
            # A link to a folder is listed among the folders: it is carried as a link, not entered.
            folder_links = [name for name in subfolders if not _is_real_folder(name, folder_fd)]
            subfolders[:] = _folders_to_enter(staged_folder, subfolders, folder_links)
            _link_entries(staged_folder, relative, [*files, *folder_links], folder_fd, left_out)
    except OSError as refused:
        raise ValueError(f"the installed version's files could not be kept: {refused}") from refused


def _folders_to_enter(
    staged_folder: Path, subfolders: list[str], folder_links: list[str],
) -> list[str]:
    """The folders the walk goes into, each made in the staged copy first. A folder the new
    package put a file in the place of is not entered: the package wins."""
    real = [name for name in subfolders
            if name not in folder_links and name != COMPILED_CACHE_DIR]
    for name in [name for name in real if not os.path.lexists(staged_folder / name)]:
        (staged_folder / name).mkdir()
    return [name for name in real if _is_staged_folder(staged_folder / name)]


def _link_entries(
    staged_folder: Path, relative: str, entries: list[str], folder_fd: int, left_out: set[str],
) -> None:
    carried = [name for name in entries
               if os.path.normpath(os.path.join(relative, name)) not in left_out
               and not os.path.lexists(staged_folder / name)]
    for name in carried:
        os.link(name, staged_folder / name, src_dir_fd=folder_fd, follow_symlinks=False)


def _is_real_folder(name: str, folder_fd: int) -> bool:
    return stat.S_ISDIR(os.stat(name, dir_fd=folder_fd, follow_symlinks=False).st_mode)


def _is_staged_folder(staged_path: Path) -> bool:
    return staged_path.is_dir() and not staged_path.is_symlink()
