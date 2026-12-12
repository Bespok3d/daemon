# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether root runs anything a plugin ships.

A service with no `runas` (or `root`) runs as root, a kernel module is loaded by root, the older
`start` and `stop` commands are run by the daemon as root, a link into an init.d folder is a boot
script root runs at every boot, a link into a system folder (a udev rule, a program on root's path,
a cron table) is read or run by root, and a `system-bin` program, in any of its variants, sits on
root's own command path. Each of them runs a file from the plugin folder, so if the runtime user
could change any file there it could run code as root.

A link target is judged where it lands: with the printer's layout and the plugin's own settings
filled in, and `..` resolved, so neither a setting nor a layout folder can aim a link at a system
folder unseen. A target that still does not name one absolute folder could land anywhere, so it
counts as read by root. Every link the printer recorded wiring for the plugin is judged too, so a
link an earlier setting aimed at a system folder still counts after a reconfigure. The plugin's
own boot script registrations are left out of that record: their scripts are root's already.

The folders named here are the plain Linux ones every printer shares, not one printer's layout.
"""

import posixpath
from pathlib import Path

from ..results import item
from .runas_refusal import runs_as_root
from .user_vars import expand, load_user_vars, with_declared_defaults
from .wiring_record import recorded_links

INIT_D_FOLDER = "init.d"
SYSTEM_BIN_CLASS = "system-bin"
ROOT_READ_FOLDERS = (
    "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/root", "/var/spool/cron",
)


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
    wired = {posixpath.normpath(link) for link in recorded_links(plugin_dir)} - registered
    return root_runs_plugin_files(manifest, {**vars, **settings}, wired)


def root_runs_plugin_files(manifest: dict, vars: dict[str, str], wired_links: set[str]) -> bool:
    raw_install = manifest.get("install", {})
    return (
        _has_root_service(raw_install)
        or bool(raw_install.get("kmodule"))
        or bool(raw_install.get("start"))
        or bool(manifest.get("stop"))
        or _links_where_root_reads(raw_install, vars)
        or any(_is_read_by_root(link) for link in wired_links)
        or _places_a_system_program(raw_install)
    )


def _is_read_by_root(target: str) -> bool:
    if not target.startswith("/") or "$" in target:
        return True
    segments = _path_segments(posixpath.normpath(target))
    if INIT_D_FOLDER in segments:
        return True
    return any(_starts_with(segments, _path_segments(folder))
               or _starts_with(_path_segments(folder), segments) for folder in ROOT_READ_FOLDERS)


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


def _links_where_root_reads(raw_install: dict, vars: dict[str, str]) -> bool:
    targets = [str(link.get("to", "")) for link in _records_in(raw_install.get("symlinks", []))]
    return any(_is_read_by_root(expand(target, vars)) for target in targets)


def _places_a_system_program(raw_install: dict) -> bool:
    placed = [
        entry
        for placement in _records_in(raw_install.get("place", []))
        for entry in (placement, *_records_in(placement.get("variants")))
    ]
    return any(entry.get("class") == SYSTEM_BIN_CLASS for entry in placed)
