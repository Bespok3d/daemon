# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who owns a plugin's files once it is on the printer.

The plugin runs as the runtime user, so its files and its data folders are that user's. Its boot
scripts, and the folders above them inside the plugin, stay root's: the printer runs them as root at
every boot (`root_only.py`), and so do the daemon's own records and the plugin folder itself
(`daemon_records.py`). A plugin root runs anything from (`root_runs.py`) stays root's whole,
data folders included: a file the runtime user could change there would let it run code as root.
Mode 755 keeps every file readable, so Klipper still reads a config such a plugin places. Run after
install, update, recovery, reconfigure and restore, so each of them also mends what an older daemon
left with the wrong owner.
"""

import grp
import os
import pwd
import subprocess
from pathlib import Path

from .. import jinni_client
from ..intent import DATA_DIR_TEMPLATE, normalize_install
from ..results import item, phase
from .daemon_records import daemon_record_paths, seal_daemon_records
from .init_scripts import boot_script_placements
from .members import stays_inside_its_parent_dir
from .owned_tree import chown_tree, root_owner
from .root_only import boot_script_chain, seal_root_only
from .root_runs import root_runs_installed_plugin
from .user_vars import expand

PLUGIN_MODE = "755"
NOT_A_DATA_FOLDER_NAME = "not one plain folder name inside the data folder"


def fix_ownership(plugin_dir: Path, manifest: dict, vars: dict[str, str]) -> dict:
    runtime_user = vars.get("RUNTIME_USER", "")
    raw_install = manifest.get("install", {})
    items = [_chmod_plugin(plugin_dir)]
    try:
        boot_placements = boot_script_placements(plugin_dir, raw_install)
    except Exception as unanswered:  # noqa: BLE001 - the jinni names the boot scripts; reported
        items.append(item("boot scripts located", ok=False, output=str(unanswered)))
        return phase("ownership", "Permissions", items)
    boot_scripts = sorted(placement["source"] for placement in boot_placements)
    registrations = {placement["destination"] for placement in boot_placements}
    root_runs, settings_items = root_runs_installed_plugin(
        plugin_dir, manifest, vars, registrations)
    items.extend(settings_items)
    if root_runs:
        items.extend(_keep_for_root(plugin_dir, raw_install, vars))
    elif runtime_user:
        items.append(_seal_records(plugin_dir))
        kept_for_root = _root_only_paths(plugin_dir, boot_scripts) | daemon_record_paths(plugin_dir)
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
        chown_tree(plugin_dir, owner, kept_for_root)
    except (KeyError, OSError) as refused:
        return item(label, ok=False, output=str(refused))
    return item(label, ok=True)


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
        for folder in [data_folder for data_folder in data_folders if data_folder.is_dir()]:
            os.chown(folder, uid, gid, follow_symlinks=False)
    except (KeyError, OSError, ValueError) as refused:
        return [item(label, ok=False, output=str(refused))]
    return [item(label, ok=True)]


def _keep_for_root(plugin_dir: Path, raw_install: dict, vars: dict[str, str]) -> list[dict]:
    label = f"{plugin_dir.name} kept for root"
    try:
        data_folders = [data_folder for data_folder in _data_folders(raw_install, vars)
                        if data_folder.is_dir()]
        for tree in [plugin_dir, *data_folders]:
            chown_tree(tree, root_owner(), set())
    except (KeyError, OSError, ValueError) as refused:
        return [item(label, ok=False, output=str(refused))]
    return [item(label, ok=True)]


def _seal_records(plugin_dir: Path) -> dict:
    label = "daemon records root-only"
    try:
        seal_daemon_records(plugin_dir)
    except (OSError, ValueError) as refused:
        return item(label, ok=False, output=str(refused))
    return item(label, ok=True)


def _seal_boot_scripts(plugin_dir: Path, boot_scripts: list[str]) -> dict:
    label = "boot scripts root-only"
    try:
        for source in boot_scripts:
            seal_root_only(plugin_dir, source)
    except (OSError, ValueError) as refused:
        return item(label, ok=False, output=str(refused))
    return item(label, ok=True)


def _user_and_group(runtime_user: str) -> tuple[int, int]:
    return pwd.getpwnam(runtime_user).pw_uid, grp.getgrnam(runtime_user).gr_gid
