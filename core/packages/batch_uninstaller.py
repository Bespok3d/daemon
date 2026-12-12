# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Removing several plugins in one go, restarting affected services only once at the end.

Mirrors the batched update (updater.py) for the removal path: each selected plugin's effect is taken
off the system with its core-service restart DEFERRED, the deduped restarts run once, then Klipper
and Moonraker are awaited healthy. A plugin still depended on by an installed plugin OUTSIDE the
selection refuses the batch unless `cascade` removes those dependents too. One plugin's removal
failure is contained so the rest of the batch still completes.
"""

from pathlib import Path

from ..safety import OperationContext, OperationKind
from .dependencies import collect_removal_closure
from .errors import DependentsError
from .plugin_dir import contained_plugin_dir
from .print_guard import guard_no_print_for_removal
from .recovery import restart_services
from .staged_update.cut_off_removal import refuse_removal_while_cut_off
from .staged_update.staging import refuse_while_cut_off
from .uninstaller import removal_restart_commands, remove_with_dependents


def _uninstall_one(plugin_root: Path, plugin_id: str, vars: dict[str, str], removed: list[str]) -> dict:  # noqa: E501
    """Remove one selected plugin (and any not-yet-removed dependents) WITHOUT restarting, contained
    so one plugin's failure does not abort the batch. Returns the per-plugin result."""
    if plugin_id in removed:
        return _removed_result(plugin_id)
    if not contained_plugin_dir(plugin_root, plugin_id).exists():
        return {"plugin_id": plugin_id, "ok": True, "skipped": True, "reason": "not installed", "log": []}  # noqa: E501
    try:
        remove_with_dependents(plugin_root, plugin_id, vars, removed)
    except Exception as exc:  # noqa: BLE001 - one plugin's removal error must NOT abort the batch
        return {"plugin_id": plugin_id, "ok": False, "skipped": False, "reason": f"uninstall error: {type(exc).__name__}: {exc}", "log": []}  # noqa: E501
    return _removed_result(plugin_id)


def _removed_result(plugin_id: str) -> dict:
    """A selected plugin an earlier removal in this batch already took out as its dependent was
    removed all the same, so it reports removed rather than "not installed"."""
    return {"plugin_id": plugin_id, "ok": True, "skipped": False, "reason": "", "log": []}


def run_uninstall_batch(plugin_root: Path, plugin_ids: list[str], vars: dict[str, str], cascade: bool = False) -> list[dict]:  # noqa: E501
    """Remove the given plugins: per-plugin results then a final (services) restart result."""
    selected_dirs = [contained_plugin_dir(plugin_root, plugin_id) for plugin_id in plugin_ids]
    for plugin_dir in selected_dirs:
        refuse_while_cut_off(plugin_dir)
    present = [plugin_dir.name for plugin_dir in selected_dirs if plugin_dir.exists()]
    if not present:
        return [_uninstall_one(plugin_root, plugin_id, vars, []) for plugin_id in plugin_ids]
    closure: list[str] = []
    for plugin_id in present:
        collect_removal_closure(plugin_root, plugin_id, closure)
    external = [plugin_id for plugin_id in closure if plugin_id not in present]
    if external and not cascade:
        raise DependentsError(present[0], external)
    refuse_removal_while_cut_off(plugin_root, closure)
    guard_no_print_for_removal(plugin_root, closure)
    restart_commands = removal_restart_commands(plugin_root, closure, vars)
    removed: list[str] = []
    results: list[dict] = []
    for plugin_id in plugin_ids:
        results.append(_uninstall_one(plugin_root, plugin_id, vars, removed))
    if restart_commands:
        only = present[0] if len(present) == 1 else None
        ctx = OperationContext(OperationKind.UNINSTALL, plugin_id=only)
        results.append(restart_services(plugin_root, restart_commands, vars, ctx))
    return results
