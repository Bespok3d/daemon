# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Give a whole folder tree to one owner, never through a link."""

import os
from pathlib import Path


def chown_tree(tree: Path, owner: tuple[int, int], kept_back: set[str]) -> None:
    """Every path in the tree except those in `kept_back`. Walked by open folder handles and never
    through a link, so a folder swapped for a link while this runs cannot aim the walk outside the
    tree."""
    uid, gid = owner
    if str(tree) not in kept_back:
        os.chown(tree, uid, gid, follow_symlinks=False)
    for folder, subfolders, files, folder_fd in os.fwalk(tree, follow_symlinks=False):
        given = [name for name in [*subfolders, *files]
                 if os.path.join(folder, name) not in kept_back]
        _chown_in_folder(given, folder_fd, owner)


def root_owner() -> tuple[int, int]:
    return os.geteuid(), os.getegid()


def _chown_in_folder(names: list[str], folder_fd: int, owner: tuple[int, int]) -> None:
    uid, gid = owner
    for name in names:
        os.chown(name, uid, gid, dir_fd=folder_fd, follow_symlinks=False)
