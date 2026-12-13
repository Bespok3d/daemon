# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The daemon's own records in a plugin folder are root's, whoever owns the rest of it.

Root acts on what they say: it runs the start commands of the stored manifest, writes the stock
copies back over the printer's own files, and puts back the links the wiring record names. At
recovery it switches back on a plugin whose switch-off marker says the safety net took it off. A
runtime user who could change one could have root run or write what it likes. The plugin folder
itself is root's too, so no record can be renamed away and replaced.
"""

import os
from pathlib import Path

from .baseline import STOCK_COPIES_DIR
from .blank_record import UNTOUCHED_BLANKS_FILE
from .owned_tree import chown_tree, root_owner
from .root_only import seal_root_only
from .signatures import SIGNATURE_MEMBER
from .switched_off_marker import DEACTIVATED_MARKER, RECOVERY_FAILURE_MARKER
from .user_vars import USER_VARS_FILE
from .wiring_record import LINK_BACKUPS_DIR, WIRING_RECORD

RECORD_FILES = (
    "manifest.json", SIGNATURE_MEMBER, USER_VARS_FILE, UNTOUCHED_BLANKS_FILE, WIRING_RECORD,
    DEACTIVATED_MARKER, RECOVERY_FAILURE_MARKER,
)
RECORD_FOLDERS = (STOCK_COPIES_DIR, LINK_BACKUPS_DIR)


def seal_daemon_records(plugin_dir: Path) -> None:
    for record in RECORD_FILES:
        seal_root_only(plugin_dir, record)
    for folder in _record_folders(plugin_dir):
        chown_tree(folder, root_owner(), set())


def daemon_record_paths(plugin_dir: Path) -> set[str]:
    """Every path that holds a record, the plugin folder included, as the tree walk names it."""
    top_level = {os.path.normpath(plugin_dir / record) for record in (".", *RECORD_FILES)}
    in_folders = {path for folder in _record_folders(plugin_dir) for path in _tree_paths(folder)}
    return top_level | in_folders


def _record_folders(plugin_dir: Path) -> list[Path]:
    candidates = [plugin_dir / name for name in RECORD_FOLDERS]
    return [folder for folder in candidates if folder.is_dir() and not folder.is_symlink()]


def _tree_paths(folder: Path) -> list[str]:
    below = [os.path.join(walked, name)
             for walked, subfolders, files in os.walk(folder) for name in [*subfolders, *files]]
    return [str(folder), *below]
