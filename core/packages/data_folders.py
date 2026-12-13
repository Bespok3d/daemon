# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin's data folders, and the ones that belong to one of its own services.

A data folder named after a service the plugin runs as a user other than root is that service's
own, so it goes, whole, to the user the printer runs that service as: only that service writes
there. It holds even in a plugin root runs something from, except for a folder that a root
service or a start command of the same plugin names: the service user could plant a file there that
root then runs, so that folder stays the plugin's. Which user stands behind a runas class is a
printer fact, so the jinni names it. Every other data folder is shared by the plugin and follows the
plugin's own owner (`ownership.py`).
"""

import pwd
from pathlib import Path

from .. import jinni_client
from ..intent import DATA_DIR_TEMPLATE, normalize_install
from ..results import item
from .members import stays_inside_its_parent_dir
from .owned_tree import chown_tree
from .runas_refusal import runs_as_root
from .user_vars import expand

NOT_A_DATA_FOLDER_NAME = "not one plain folder name inside the data folder"
DAEMON_FOLDER_NAME = "daemon"
SERVICE_FOLDERS_LABEL = "data folders to the users their services run as"


def shared_data_folders(manifest: dict, vars: dict[str, str]) -> list[Path]:
    """The data folders no single non-root service of the plugin owns."""
    data_folders = declared_data_folders(manifest, vars)
    owned_folders = _service_owned_folders(manifest, vars, data_folders)
    return [folder for folder in data_folders if folder not in owned_folders]


def declared_data_folders(manifest: dict, vars: dict[str, str]) -> list[Path]:
    return _data_folders(manifest.get("install", {}), vars)


def give_service_folders(manifest: dict, vars: dict[str, str]) -> list[dict]:
    try:
        data_folders = declared_data_folders(manifest, vars)
        owned_folders = _service_owned_folders(manifest, vars, data_folders)
        if not owned_folders:
            return []
        for folder, service in owned_folders.items():
            _give_to_service(folder, service)
    except Exception as refused:  # noqa: BLE001 - the jinni names the user; a refusal is reported
        return [item(SERVICE_FOLDERS_LABEL, ok=False, output=str(refused))]
    return [item(SERVICE_FOLDERS_LABEL, ok=True)]


def _data_folders(raw_install: dict, vars: dict[str, str]) -> list[Path]:
    """The data folders the install declares. A name that is not one plain folder name would aim
    the chown at a folder outside the data folder, and `daemon` at the daemon's own code beside the
    data folders, so either is refused rather than given away."""
    names = normalize_install(raw_install, jinni_client.variant_facts())["data_names"]
    escaping = [str(name) for name in names
                if not stays_inside_its_parent_dir(name) or name == DAEMON_FOLDER_NAME]
    if escaping:
        raise ValueError(f"{', '.join(escaping)}: {NOT_A_DATA_FOLDER_NAME}")
    return [Path(expand(DATA_DIR_TEMPLATE.format(name=name), vars)) for name in names]


def _service_owned_folders(
    manifest: dict, vars: dict[str, str], data_folders: list[Path]
) -> dict[Path, dict]:
    services = [service for service in _listed(manifest.get("install", {}).get("service"))
                if isinstance(service, dict)]
    non_root_services = {str(service.get("name")): service for service in services
                         if not runs_as_root(service.get("runas"))}
    root_command_lines = _root_command_lines(manifest, services, vars)
    return {folder: non_root_services[folder.name] for folder in data_folders
            if folder.name in non_root_services and str(folder) not in root_command_lines}


def _root_command_lines(manifest: dict, services: list[dict], vars: dict[str, str]) -> str:
    root_services = [service for service in services if runs_as_root(service.get("runas"))]
    service_words = [word for service in root_services
                     for word in [service.get("command", ""), *_listed(service.get("args"))]]
    words = [*service_words, *_listed(manifest.get("install", {}).get("start"))]
    return "\n".join(expand(str(word), vars) for word in words)


def _listed(declared: object) -> list:
    return declared if isinstance(declared, list) else []


def _give_to_service(folder: Path, service: dict) -> None:
    if not folder.is_dir():
        return
    service_user = pwd.getpwnam(jinni_client.service_user(service))
    chown_tree(folder, (service_user.pw_uid, service_user.pw_gid), set())
