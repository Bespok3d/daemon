# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who owns a plugin's files once it is on the printer.

The plugin runs as the runtime user, so its files and its data folders are that user's. Its boot
scripts, and the folders above them inside the plugin, stay root's: the printer runs them as root at
every boot (`root_only.py`). Run after install, update, recovery, reconfigure and restore, so each
of them also mends what an older daemon left with the wrong owner.
"""

import grp
import os
import pwd
import subprocess
from pathlib import Path

from .. import jinni_client
from ..intent import DATA_DIR_TEMPLATE, normalize_install
from ..results import item, phase
from .init_scripts import boot_script_sources
from .members import stays_inside_its_parent_dir
from .root_only import boot_script_chain, seal_boot_script
from .user_vars import expand

PLUGIN_MODE = "755"
NOT_A_DATA_FOLDER_NAME = "not one plain folder name inside the data folder"


def fix_ownership(plugin_dir: Path, manifest: dict, vars: dict[str, str]) -> dict:
    runtime_user = vars.get("RUNTIME_USER", "")
    raw_install = manifest.get("install", {})
    items = [_chmod_plugin(plugin_dir)]
    try:
        boot_scripts = sorted(boot_script_sources(plugin_dir, raw_install))
    except Exception as unanswered:  # noqa: BLE001 - the jinni names the boot scripts; reported
        items.append(item("boot scripts located", ok=False, output=str(unanswered)))
        return phase("ownership", "Permissions", items)
    if runtime_user:
        kept_for_root = _root_only_paths(plugin_dir, boot_scripts)
        items.append(_give_plugin(plugin_dir, runtime_user, kept_for_root))
        items.extend(_give_data_folders(raw_install, vars, runtime_user))
    items.append(_seal_boot_scripts(plugin_dir, boot_scripts))
    return phase("ownership", "Permissions", items)


def _chmod_plugin(plugin_dir: Path) -> dict:
    chmod_result = subprocess.run(
        ["chmod", "-R", PLUGIN_MODE, str(plugin_dir)], capture_output=True, check=False,
    )
    return item(f"chmod -R {PLUGIN_MODE} {plugin_dir.name}", ok=chmod_result.returncode == 0)


def _root_only_paths(plugin_dir: Path, boot_scripts: list[str]) -> set[str]:
    return {
        os.path.normpath(plugin_dir / chained)
        for source in boot_scripts for chained in boot_script_chain(source)
    }


def _give_plugin(plugin_dir: Path, runtime_user: str, kept_for_root: set[str]) -> dict:
    label = f"chown -R {runtime_user} {plugin_dir.name}"
    try:
        owner = _user_and_group(runtime_user)
        _chown_tree(plugin_dir, owner, kept_for_root)
    except (KeyError, OSError) as refused:
        return item(label, ok=False, output=str(refused))
    return item(label, ok=True)


def _chown_tree(plugin_dir: Path, owner: tuple[int, int], kept_for_root: set[str]) -> None:
    """Walked by open folder handles and never through a link, so a folder the plugin swaps for a
    link while this runs cannot aim the walk outside the plugin."""
    uid, gid = owner
    if str(plugin_dir) not in kept_for_root:
        os.chown(plugin_dir, uid, gid, follow_symlinks=False)
    for folder, subfolders, files, folder_fd in os.fwalk(plugin_dir, follow_symlinks=False):
        given = [name for name in [*subfolders, *files]
                 if os.path.join(folder, name) not in kept_for_root]
        _chown_in_folder(given, folder_fd, owner)


def _chown_in_folder(names: list[str], folder_fd: int, owner: tuple[int, int]) -> None:
    uid, gid = owner
    for name in names:
        os.chown(name, uid, gid, dir_fd=folder_fd, follow_symlinks=False)


def _data_folders(raw_install: dict, vars: dict[str, str]) -> list[Path]:
    """The data folders the install declares. A name that is not one plain folder name would aim
    the chown at a folder outside the data folder, so it is refused rather than given away."""
    names = normalize_install(raw_install, jinni_client.variant_facts())["data_names"]
    escaping = [str(name) for name in names if not stays_inside_its_parent_dir(name)]
    if escaping:
        raise ValueError(f"{', '.join(escaping)}: {NOT_A_DATA_FOLDER_NAME}")
    return [Path(expand(DATA_DIR_TEMPLATE.format(name=name), vars)) for name in names]


def _give_data_folders(raw_install: dict, vars: dict[str, str], runtime_user: str) -> list[dict]:
    """Only the folder itself: what the plugin keeps in it is already its own. A folder an older
    daemon created as root is mended here too."""
    label = f"data folders to {runtime_user}"
    try:
        data_folders = _data_folders(raw_install, vars)
        if not data_folders:
            return []
        uid, gid = _user_and_group(runtime_user)
        for folder in [data for data in data_folders if data.is_dir()]:
            os.chown(folder, uid, gid, follow_symlinks=False)
    except (KeyError, OSError, ValueError) as refused:
        return [item(label, ok=False, output=str(refused))]
    return [item(label, ok=True)]


def _seal_boot_scripts(plugin_dir: Path, boot_scripts: list[str]) -> dict:
    label = "boot scripts root-only"
    try:
        for source in boot_scripts:
            seal_boot_script(plugin_dir, source)
    except (OSError, ValueError) as refused:
        return item(label, ok=False, output=str(refused))
    return item(label, ok=True)


def _user_and_group(runtime_user: str) -> tuple[int, int]:
    return pwd.getpwnam(runtime_user).pw_uid, grp.getgrnam(runtime_user).gr_gid
