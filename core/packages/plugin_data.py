# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin's own data: the data folders only it declares, packed for the user's backup or erased
when the user removes the plugin and asks for its data to go too.

A data folder another installed plugin also creates, as its own data folder or through a legacy
`dirs` entry, holds that plugin's data as well, so neither the backup nor the erase touches it. A
neighbour whose manifest cannot be read could share any folder, so both stop rather than guess.
Only the declared folders inside the data folder count, never the plugin's code or a system
folder: the names are checked the way ownership checks them.
"""

import io
import os
import shutil
import tarfile
from functools import partial
from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from .data_folders import declared_data_folders
from .manifest import installed_manifest_dirs, readable_manifest
from .plugin_dir import contained_plugin_dir
from .user_vars import expand, load_user_vars

# The archive is built in memory on a printer with about half a gigabyte free, during a print too.
BACKUP_SIZE_CAP_BYTES = 64 * 1024 * 1024
OWN_MANIFEST_UNREADABLE = "its manifest cannot be read, so where its data is kept is not known"
NEIGHBOUR_MANIFEST_UNREADABLE = "its manifest cannot be read, so which data folders it shares is not known"  # noqa: E501
BACKUP_TOO_LARGE = "its data is larger than 64 MB, too large to back up from the app"


def own_data_folders(plugin_root: Path, plugin_id: str, vars: dict[str, str]) -> list[Path]:
    """The data folders this plugin declares and no other installed plugin creates."""
    plugin_dir = contained_plugin_dir(plugin_root, plugin_id)
    if not plugin_dir.exists():
        raise FileNotFoundError(f"{plugin_id} is not installed")
    manifest = readable_manifest(plugin_dir)
    if manifest is None:
        raise ValueError(f"{plugin_id}: {OWN_MANIFEST_UNREADABLE}")
    claimed_paths = _paths_other_plugins_create(plugin_root, plugin_id, vars)
    return [folder for folder in declared_data_folders(manifest, vars)
            if not _also_claimed(folder, claimed_paths)]


def erase_data_folders(data_folders: list[Path]) -> None:
    for data_folder in data_folders:
        _erase(data_folder)


def pack_data_folders(data_folders: list[Path]) -> bytes | None:
    """The folders as one gzipped tar, each under its own name, or None when none of them is there.
    Built in memory, so the archive, which can hold the plugin's secrets, never lands in a file on
    the printer. A link inside is packed as a link, never followed out of the folder."""
    present_folders = [folder for folder in data_folders
                       if folder.is_dir() and not folder.is_symlink()]
    if not present_folders:
        return None
    if sum(_folder_size(folder) for folder in present_folders) > BACKUP_SIZE_CAP_BYTES:
        raise ValueError(BACKUP_TOO_LARGE)
    archive_bytes = io.BytesIO()
    with tarfile.open(fileobj=archive_bytes, mode="w:gz") as archive:
        for data_folder in present_folders:
            archive.add(data_folder, arcname=data_folder.name,
                        filter=partial(_unless_hard_linked, data_folder.parent))
    return archive_bytes.getvalue()


def _paths_other_plugins_create(plugin_root: Path, plugin_id: str, vars: dict[str, str]) -> list[Path]:  # noqa: E501
    variant_facts = jinni_client.variant_facts()
    return [created for plugin_dir in installed_manifest_dirs(plugin_root)
            if plugin_dir.name != plugin_id
            for created in _created_folders(plugin_dir, vars, variant_facts)]


def _created_folders(plugin_dir: Path, vars: dict[str, str], variant_facts: dict[str, str]) -> list[Path]:  # noqa: E501
    manifest = readable_manifest(plugin_dir)
    if manifest is None:
        raise ValueError(f"{plugin_dir.name}: {NEIGHBOUR_MANIFEST_UNREADABLE}")
    try:
        created = normalize_install(manifest.get("install", {}), variant_facts)["dirs"]
    except (ValueError, AttributeError, TypeError) as unreadable:
        raise ValueError(f"{plugin_dir.name}: {NEIGHBOUR_MANIFEST_UNREADABLE}") from unreadable
    full_vars = {**vars, **load_user_vars(plugin_dir)}
    return [Path(os.path.normpath(expand(str(folder), full_vars))) for folder in created]


def _also_claimed(data_folder: Path, claimed_paths: list[Path]) -> bool:
    """A folder another plugin creates, or creates something inside, holds its data too."""
    return any(claimed.is_relative_to(data_folder) for claimed in claimed_paths)


def _folder_size(data_folder: Path) -> int:
    return sum(os.lstat(os.path.join(walked_dir, file_name)).st_size
               for walked_dir, _, file_names in os.walk(data_folder) for file_name in file_names)


def _unless_hard_linked(data_root: Path, member: tarfile.TarInfo) -> tarfile.TarInfo | None:
    """A file with a second name may be one the service user linked in from outside its folder,
    a root-only secret for example, so it stays out of the backup."""
    if member.islnk():
        return None
    if member.isreg() and os.lstat(data_root / member.name).st_nlink > 1:
        return None
    return member


def _erase(data_folder: Path) -> None:
    """A folder replaced by a link loses only the link: what it points at is not this plugin's."""
    if data_folder.is_symlink():
        data_folder.unlink()
    elif data_folder.is_dir():
        shutil.rmtree(data_folder)
