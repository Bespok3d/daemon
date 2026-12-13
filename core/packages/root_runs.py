# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether root runs anything a plugin ships, by the rule `bespok3d_contract` holds once for the
store, the builder and the printer.

The printer judges a link where it lands: with the printer's layout and the plugin's own settings
filled in, so neither a setting nor a layout folder can aim a link at a system folder unseen. A
landing place inside the Bespok3d folder (or a folder above it) is handed to the rule as a
`$BESPOK3D` path, which the rule judges by the Bespok3d folders root runs or reads; a name still
left unfilled could land anywhere, so it counts as root's. Every link the printer recorded wiring
for the plugin is judged too, so a link an earlier setting aimed at a system folder still counts
after a reconfigure. The plugin's own boot script registrations are left out of that record: their
scripts are root's already.
The shared rule counts a `klipper` or `default` service as root's because the store cannot tell
which printer a plugin lands on; the printer knows, and counts one only when its Klipper user
(`$RUNTIME_USER`) is root.
"""

import posixpath
from pathlib import Path

from bespok3d_contract import root_runs_plugin_files as root_runs_unlinked_manifest
from bespok3d_contract.root_runs import LAYOUT_NAME_SIGN, LAYOUT_ROOT_NAME, is_read_by_root
from bespok3d_contract.runas import MAYBE_ROOT_RUNAS_CLASSES

from ..results import item
from .runas_refusal import runs_as_root
from .user_vars import expand, load_user_vars, with_declared_defaults, with_layout_winning
from .wiring_record import recorded_links

BESPOK3D_LAYOUT_KEY = LAYOUT_ROOT_NAME.removeprefix(LAYOUT_NAME_SIGN)
RUNTIME_USER_LAYOUT_KEY = "RUNTIME_USER"
ROOT_USER = "root"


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
    return root_runs_plugin_files(manifest, vars, wired, settings)


def root_runs_plugin_files(
    manifest: dict, layout: dict[str, str], wired_links: set[str],
    settings: dict[str, str] | None = None,
) -> bool:
    """The Bespok3d folder comes from the printer's layout alone: a plugin setting of the same name
    must not move where the rule looks for the folders root runs."""
    raw_install = manifest.get("install", {})
    filled_in = with_layout_winning(layout, settings or {})
    link_targets = [expand(str(link.get("to", "")), filled_in)
                    for link in _records_in(raw_install.get("symlinks", []))]
    unlinked_manifest = {**manifest, "install": {**raw_install, "symlinks": [], "service": []}}
    bespok3d_folder = layout.get(BESPOK3D_LAYOUT_KEY, LAYOUT_NAME_SIGN)
    bespok3d_root = _path_segments(posixpath.normpath(bespok3d_folder))
    services = _records_in(raw_install.get("service", []))
    return (
        _has_root_service(services, layout)
        or root_runs_unlinked_manifest(unlinked_manifest)
        or any(_lands_where_root_reads(target, bespok3d_root)
               for target in (*link_targets, *wired_links))
    )


def _has_root_service(services: list[dict], layout: dict[str, str]) -> bool:
    klipper_user_is_root = layout.get(RUNTIME_USER_LAYOUT_KEY) == ROOT_USER
    return any(
        runs_as_root(service.get("runas"))
        or (klipper_user_is_root and service.get("runas") in MAYBE_ROOT_RUNAS_CLASSES)
        for service in services
    )


def _lands_where_root_reads(target: str, bespok3d_root: list[str]) -> bool:
    if LAYOUT_NAME_SIGN in target:
        return True
    return is_read_by_root(target) or is_read_by_root(_as_layout_path(target, bespok3d_root))


def _as_layout_path(target: str, bespok3d_root: list[str]) -> str:
    """The rule knows the Bespok3d folders root runs only by their `$BESPOK3D` name."""
    segments = _path_segments(target)
    if not target.startswith("/") or LAYOUT_NAME_SIGN in "".join(bespok3d_root):
        return target
    if _starts_with(bespok3d_root, segments):
        return LAYOUT_ROOT_NAME
    if not _starts_with(segments, bespok3d_root):
        return target
    return "/".join((LAYOUT_ROOT_NAME, *segments[len(bespok3d_root):]))


def _path_segments(path: str) -> list[str]:
    return [segment for segment in path.split("/") if segment not in ("", ".")]


def _starts_with(segments: list[str], prefix: list[str]) -> bool:
    return segments[: len(prefix)] == prefix


def _records_in(entries: object) -> list[dict]:
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]
