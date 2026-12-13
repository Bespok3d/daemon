# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Uninstalling a plugin: take its effect off the system and restart the services its removal needs.

Removal is reference-counted and cascades dependents-first: a plugin that other installed plugins
still depend on is refused unless `cascade` removes them too. Taking a plugin off the system runs
its stop commands, removes its symlinks, restores any files it patched, drops its baked-dep links
and venv, and deletes its directory. Install runs a plugin's `restart` hooks so its config takes
effect; uninstall runs the same hooks so the REMOVAL takes effect (Klipper keeps a now-deleted
[section] loaded, and nginx a removed web location, until the service restarts).

The orchestrator (`core/packages/__init__.py`) owns the plugin root and passes it in.
"""

import logging
import shutil
from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from ..safety import OperationContext, OperationKind
from .deactivation import run_stop_commands
from .dependencies import collect_removal_closure, installed_dependents
from .errors import DependentsError
from .lost_manifest_restore import restore_originals_without_manifest
from .manifest import readable_manifest
from .patch_reversion import revert_patched_files
from .placement import remove_plugin_symlinks
from .plugin_data import erase_data_folders, own_data_folders
from .plugin_dir import contained_plugin_dir
from .plugin_venv import remove_plugin_venv
from .print_guard import guard_no_print_for_removal
from .python_deps import remove_plugin_site_links
from .recovery import restart_services
from .settle_originals import settle_kept_originals_before_removal
from .staged_update.cut_off_removal import refuse_removal_while_cut_off
from .staged_update.staging import refuse_while_cut_off
from .user_vars import expand, load_user_vars, with_layout_winning

_log = logging.getLogger(__name__)


def _uninstall_from_manifest(plugin_dir: Path, manifest: dict, vars: dict[str, str]) -> None:
    install_spec = normalize_install(manifest.get("install", {}), jinni_client.variant_facts())
    full_vars = with_layout_winning(vars, load_user_vars(plugin_dir))
    # After a firmware update the kept copies are the old firmware's files: never write those back.
    # First, so a printer that cannot be read stops the removal before anything is taken off.
    settle_kept_originals_before_removal(plugin_dir, manifest, full_vars)
    run_stop_commands(install_spec["stops"] + manifest.get("stop", []), full_vars)
    remove_plugin_symlinks(install_spec["symlinks"], plugin_dir, full_vars)
    revert_patched_files(plugin_dir, install_spec["patches"], full_vars)


def _remove_one(plugin_dir: Path, vars: dict[str, str]) -> None:
    """Take one plugin off the system and delete its directory. A plugin whose manifest cannot be
    read is still taken off it: its kept originals name the files it patched, and this is the last
    moment they exist, because the delete below takes them with it."""
    manifest = readable_manifest(plugin_dir)
    if manifest is None:
        restore_originals_without_manifest(plugin_dir)
        remove_plugin_symlinks([], plugin_dir, vars)
    else:
        _uninstall_from_manifest(plugin_dir, manifest, vars)
    remove_plugin_site_links(plugin_dir, vars)
    remove_plugin_venv(plugin_dir.name, vars)
    shutil.rmtree(plugin_dir)


def remove_with_dependents(plugin_root: Path, plugin_id: str, vars: dict[str, str], removed: list[str]) -> None:  # noqa: E501
    """Remove a plugin and its installed dependents, dependents first, appending each removed id to
    `removed` (which dedupes across calls). Public so the batch path reuses one removal walk."""
    closure: list[str] = []
    collect_removal_closure(plugin_root, plugin_id, closure)
    for closure_plugin in closure:
        plugin_dir = contained_plugin_dir(plugin_root, closure_plugin)
        if plugin_dir.exists() and closure_plugin not in removed:
            _remove_one(plugin_dir, vars)
            removed.append(closure_plugin)


def _manifest_restart_commands(manifest: dict, vars: dict[str, str]) -> list[str]:
    """The restart hooks one manifest declares, resolved to expanded shell commands. A hook the
    device does not recognize is skipped: removal is lenient, never refused over an unknown hook."""
    hooks = manifest.get("install", {}).get("restart", [])
    commands = [jinni_client.restart_command(hook) for hook in hooks]
    return [expand(command, vars) for command in commands if command is not None]


def removal_restart_commands(plugin_root: Path, plugin_ids: list[str], vars: dict[str, str]) -> list[str]:  # noqa: E501
    """The core-service restart hooks the plugins being removed declare, expanded and deduped.

    Public so the batch path collects each plugin's restart hooks before any dir is gone."""
    commands: list[str] = []
    for plugin_id in plugin_ids:
        manifest = readable_manifest(contained_plugin_dir(plugin_root, plugin_id))
        if manifest is not None:
            commands.extend(_manifest_restart_commands(manifest, vars))
    return list(dict.fromkeys(commands))


def remove_all_plugins(plugin_root: Path, vars: dict[str, str]) -> list[str]:
    """Remove every plugin's effect and files WITHOUT restarting, returning the deduped core-service
    restart commands so the caller restarts ONCE after everything is gone. teardown's path: removing
    each plugin through run_uninstall bounced Klipper/Moonraker per plugin and waited on health each
    pass (the restart storm). Collect the restart hooks up front (the manifests are read before the
    dirs are deleted), then remove unconditionally (a full teardown takes everything, so dependents
    and conflicts are moot); best-effort so one bad plugin never strands the rest."""
    if not plugin_root.exists():
        return []
    plugin_ids = [plugin_dir.name for plugin_dir in plugin_root.iterdir() if plugin_dir.is_dir()]
    restart_commands = removal_restart_commands(plugin_root, plugin_ids, vars)
    for plugin_id in plugin_ids:
        try:
            _remove_one(plugin_root / plugin_id, vars)
        except Exception:  # noqa: BLE001  teardown is best-effort: keep removing the rest
            _log.exception("teardown could not remove plugin %s", plugin_id)
    return restart_commands


def run_uninstall(plugin_root: Path, plugin_id: str, vars: dict[str, str], cascade: bool = False, erase_data: bool = False) -> list[str]:  # noqa: E501
    """Remove a plugin. Refuses if installed dependents need it, unless cascade removes them too.
    With `erase_data` the target's own data folders go too; its dependents keep theirs.

    Returns the ids removed, dependents first, target last.

    A plugin that is not there is already in the state the caller asked for, so removing it
    again reports nothing removed instead of failing: a retry after a removal that died partway,
    or a second click, must never leave the caller stuck on an error it cannot act on.
    """
    plugin_dir = contained_plugin_dir(plugin_root, plugin_id)
    refuse_while_cut_off(plugin_dir)
    if not plugin_dir.exists():
        return []
    dependents = installed_dependents(plugin_root, plugin_id)
    if dependents and not cascade:
        raise DependentsError(plugin_id, dependents)
    closure: list[str] = []
    collect_removal_closure(plugin_root, plugin_id, closure)
    refuse_removal_while_cut_off(plugin_root, closure)
    guard_no_print_for_removal(plugin_root, closure)
    restart_commands = removal_restart_commands(plugin_root, closure, vars)
    data_folders = own_data_folders(plugin_root, plugin_id, vars) if erase_data else []
    removed: list[str] = []
    remove_with_dependents(plugin_root, plugin_id, vars, removed)
    if restart_commands:
        restart_services(plugin_root, restart_commands, vars, OperationContext(OperationKind.UNINSTALL, plugin_id))  # noqa: E501
    erase_data_folders(data_folders)
    return removed
