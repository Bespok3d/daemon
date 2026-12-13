# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether root runs anything a plugin ships.

A service with no `runas` (or `root`) runs as root, a kernel module is loaded by root, the older
`start` and `stop` commands are run by the daemon as root, a link into an init.d folder is a boot
script root runs at every boot, a link into a system folder (a udev rule, a program on root's path,
a cron table) is read or run by root, a `system-bin` program sits on root's own command path, a
`kernel-module` is loaded by root at boot, and a `web-location` is read by the web server, which
starts as root, all of them in any of their variants. Each of them runs a file from the plugin
folder, so if the runtime user could change any file there it could run code as root. A web
interface module (`ui-module`) is not root's: the browser runs it, and the printer serves it as the
Klipper user.

A link target is judged where it lands: with the printer's layout and the plugin's own settings
filled in, so neither a setting nor a layout folder can aim a link at a system folder unseen. A `..`
step counts as read by root: a printer link on the way (the DHCP lease folder links into the
Bespok3d tree) can carry it anywhere. A target that still does not name one absolute folder could
land anywhere, so it counts too, and so does a link into, or at a folder above, a system folder or a
Bespok3d folder root runs or reads: the boot scripts and web server settings under `$BESPOK3D/etc`,
the programs, modules and Python environments, the daemon's own code in `$BESPOK3D/var/lib/daemon`,
the access list in `auth`, the process numbers in `run`, the `var/db` and `var/active-watch`
folders, and every plugin's folder in `usr/local/plugins` (a link there takes the place of a
plugin's file, or of its manifest, which names what root starts).
Every link the printer recorded wiring for the plugin is judged too, so a link an earlier setting
aimed at a system folder still counts after a reconfigure. The plugin's own boot script
registrations are left out of that record: their scripts are root's already.

The folders named here are the plain Linux ones every printer shares, not one printer's layout.
"""

import posixpath
from pathlib import Path

from ..results import item
from .runas_refusal import runs_as_root
from .user_vars import expand, load_user_vars, with_declared_defaults, with_layout_winning
from .wiring_record import recorded_links

INIT_D_FOLDER = "init.d"
PARENT_FOLDER = ".."
ROOT_READ_CLASSES = frozenset({"system-bin", "kernel-module", "web-location"})
ROOT_READ_FOLDERS = (
    "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/root", "/var/spool/cron",
)
LAYOUT_ROOT_FOLDERS = tuple(
    f"$BESPOK3D/{folder}"
    for folder in (
        "bin", "sbin", "etc", "lib", "venv", "venv-plugins", "var/lib/daemon", "auth", "run",
        "var/db", "var/active-watch", "usr/local/plugins",
    )
)
LAYOUT_NAME_SIGN = "$"


def root_runs_installed_plugin(
    plugin_dir: Path, manifest: dict, vars: dict[str, str], boot_registrations: set[str]
) -> tuple[bool, list[dict]]:
    """Unreadable saved settings leave where a link lands unknown, so the plugin stays root's."""
    try:
        return _root_runs_with_settings(plugin_dir, manifest, vars, boot_registrations), []
    except (OSError, ValueError, TypeError, AttributeError) as unreadable:
        return True, [item("plugin settings read", ok=False, output=str(unreadable))]


def _root_runs_with_settings(
    plugin_dir: Path, manifest: dict, vars: dict[str, str], boot_registrations: set[str]
) -> bool:
    settings = with_declared_defaults(manifest, load_user_vars(plugin_dir))
    registered = {posixpath.normpath(expand(path, vars)) for path in boot_registrations}
    wired = {link for link in recorded_links(plugin_dir)
             if posixpath.normpath(link) not in registered}
    return root_runs_plugin_files(manifest, with_layout_winning(vars, settings), wired)


def root_runs_plugin_files(manifest: dict, vars: dict[str, str], wired_links: set[str]) -> bool:
    raw_install = manifest.get("install", {})
    root_folders = _root_read_folders(vars)
    return (
        _has_root_service(raw_install)
        or bool(raw_install.get("kmodule"))
        or bool(raw_install.get("start"))
        or bool(manifest.get("stop"))
        or _links_where_root_reads(raw_install, vars, root_folders)
        or any(_is_read_by_root(link, root_folders) for link in wired_links)
        or _places_what_root_reads(raw_install)
    )


def _root_read_folders(vars: dict[str, str]) -> list[list[str]]:
    layout_folders = [expand(folder, vars) for folder in LAYOUT_ROOT_FOLDERS]
    known_layout_folders = [folder for folder in layout_folders if LAYOUT_NAME_SIGN not in folder]
    return [_path_segments(posixpath.normpath(folder))
            for folder in (*ROOT_READ_FOLDERS, *known_layout_folders)]


def _is_read_by_root(target: str, root_folders: list[list[str]]) -> bool:
    segments = _path_segments(target)
    if not target.startswith("/") or LAYOUT_NAME_SIGN in target:
        return True
    if INIT_D_FOLDER in segments or PARENT_FOLDER in segments:
        return True
    return any(_starts_with(segments, folder) or _starts_with(folder, segments)
               for folder in root_folders)


def _path_segments(path: str) -> list[str]:
    return [segment for segment in path.split("/") if segment not in ("", ".")]


def _starts_with(segments: list[str], prefix: list[str]) -> bool:
    return segments[: len(prefix)] == prefix


def _records_in(entries: object) -> list[dict]:
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _has_root_service(raw_install: dict) -> bool:
    return any(runs_as_root(service.get("runas"))
               for service in _records_in(raw_install.get("service", [])))


def _links_where_root_reads(
    raw_install: dict, vars: dict[str, str], root_folders: list[list[str]]
) -> bool:
    targets = [str(link.get("to", "")) for link in _records_in(raw_install.get("symlinks", []))]
    return any(_is_read_by_root(expand(target, vars), root_folders) for target in targets)


def _places_what_root_reads(raw_install: dict) -> bool:
    placed = [
        entry
        for placement in _records_in(raw_install.get("place", []))
        for entry in (placement, *_records_in(placement.get("variants")))
    ]
    return any(entry.get("class") in ROOT_READ_CLASSES for entry in placed)
