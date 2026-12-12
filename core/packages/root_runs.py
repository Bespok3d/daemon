# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether root runs anything a plugin ships.

A service with no `runas` (or `root`) runs as root, a kernel module is loaded by root, the older
`start` and `stop` commands are run by the daemon as root, a link into an init.d folder is a boot
script root runs at every boot, and a `system-bin` program sits on root's own command path. Each of
them runs a file from the plugin folder, so if the runtime user could change any file there it
could run code as root.
"""

from pathlib import PurePosixPath

from .runas_refusal import runs_as_root

INIT_D_FOLDER = "init.d"
SYSTEM_BIN_CLASS = "system-bin"


def root_runs_plugin_files(manifest: dict) -> bool:
    raw_install = manifest.get("install", {})
    return (
        _has_root_service(raw_install)
        or bool(raw_install.get("kmodule"))
        or bool(raw_install.get("start"))
        or bool(manifest.get("stop"))
        or _links_a_boot_script(raw_install)
        or _places_a_system_program(raw_install)
    )


def _has_root_service(raw_install: dict) -> bool:
    services = raw_install.get("service", [])
    return any(runs_as_root(service.get("runas")) for service in services
               if isinstance(service, dict))


def _links_a_boot_script(raw_install: dict) -> bool:
    links = raw_install.get("symlinks", [])
    return any(INIT_D_FOLDER in PurePosixPath(str(link.get("to", ""))).parts
               for link in links if isinstance(link, dict))


def _places_a_system_program(raw_install: dict) -> bool:
    placements = raw_install.get("place", [])
    return any(placement.get("class") == SYSTEM_BIN_CLASS
               for placement in placements if isinstance(placement, dict))
