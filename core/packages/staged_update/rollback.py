# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Put the installed version back when its update failed, or was cut off part way.

The new version is switched off first, so nothing of it stays wired or patched on the printer. The
replaced version then takes the plugin's name again and is re-applied the way a recovery re-applies
a plugin, so its links, patches and services are back. Its services start with the caller's restart,
as every install's do. The new version is dropped last: a cut that stops this part way leaves its
slot, and the next start of the daemon finishes the work from where it stopped.
"""

import logging
from pathlib import Path

from ...results import item, phase
from ..deactivation import deactivate_plugin
from ..manifest import readable_manifest
from ..placement_vars import placement_vars
from ..recovery import ServiceLedger, recover_one
from ..switched_off_marker import DEACTIVATED_MARKER
from ..user_vars import load_user_vars
from .staging import drop_rolled_back, holds_replaced_version, put_back_replaced

_ROLLED_BACK = "the update did not finish, so the installed version was put back"
_log = logging.getLogger(__name__)


def roll_back_contained(plugin_dir: Path, base_vars: dict[str, str]) -> tuple[dict, list[str]]:
    """`roll_back`, where an error is a failed phase. The slot it could not settle stays, so the
    next start of the daemon tries again, and the plugin's installs are refused until then."""
    try:
        return roll_back(plugin_dir, base_vars)
    except Exception as refused:  # noqa: BLE001 - reported as a phase, retried at the next start
        _log.exception("could not put back the installed version of %s", plugin_dir.name)
        return rollback_phase(False, f"{plugin_dir.name}: {refused}"), []


def roll_back(plugin_dir: Path, base_vars: dict[str, str]) -> tuple[dict, list[str]]:
    """The phase that reports the put-back, and the old version's deferred restart commands."""
    if holds_replaced_version(plugin_dir):
        _switch_off_new_version(plugin_dir, base_vars)
        put_back_replaced(plugin_dir)
    rolled_back, deferred = _reapply_old_version(plugin_dir, base_vars)
    drop_rolled_back(plugin_dir)
    return rolled_back, deferred


def _switch_off_new_version(plugin_dir: Path, base_vars: dict[str, str]) -> None:
    """Always, even when it is marked off already: a cut can leave the mark with the switch-off
    unfinished, and switching off again only undoes what is still there."""
    if not plugin_dir.is_dir():
        return
    new_vars = placement_vars(base_vars, load_user_vars(plugin_dir), plugin_dir.name)
    deactivate_plugin(plugin_dir, new_vars, _ROLLED_BACK)


def _reapply_old_version(plugin_dir: Path, base_vars: dict[str, str]) -> tuple[dict, list[str]]:
    manifest = readable_manifest(plugin_dir)
    if manifest is None:
        return rollback_phase(False, "the installed version's manifest cannot be read"), []
    if (plugin_dir / DEACTIVATED_MARKER).exists():
        return rollback_phase(True, "the installed version was switched off, and stays off"), []
    reapplied, deferred = recover_one(plugin_dir, manifest, ServiceLedger(set(), set()), base_vars)
    return rollback_phase(reapplied["ok"], reapplied["reason"]), deferred


def rollback_phase(ok: bool, output: str) -> dict:
    return phase("rollback", "Put back the installed version",
                 [item(_ROLLED_BACK, ok=ok, output=output)])
