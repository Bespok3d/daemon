# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What an install leaves on the printer once its phases have run.

An install that fully worked keeps the new version, and an update drops the version it replaced. A
failed first install comes off the printer, and a failed update puts the installed version back, so
the user is never left with the new version switched off and the old one gone. Every step here
reports an error as a failed phase: one that raised would leave the update half settled.
"""

import logging
import shutil
from pathlib import Path

from ...results import item, phase
from ...safety import OperationKind
from ..deactivation import finalize_install_outcome
from ..manifest import readable_manifest
from ..recovery import op_context, restart_phases
from .rollback import roll_back_contained
from .staging import keep_new_version

_log = logging.getLogger(__name__)

# The put-back version's restart has its own phase, so the app names it apart from the services
# restart of the version that just failed.
_PUT_BACK_RESTART_ID = "restart-installed"
_PUT_BACK_RESTART_LABEL = "Restart the installed version"
_SERVICES_RESTART_ID = "restart"


def finalized(plugin_dir: Path, vars: dict[str, str], log: list[dict]) -> list[dict]:
    """The log once `finalize_install_outcome` has settled it, with one more failed phase when
    that raised, so the update is undone rather than left half switched off."""
    try:
        finalize_install_outcome(plugin_dir, vars, log)
    except Exception as failed:  # noqa: BLE001 - a raise here would skip the put-back
        _log.exception("could not settle the install of %s", plugin_dir.name)
        return [*log, _failed_phase("finalize", "Settle the install", failed)]
    return log


def kept_or_undone(plugin_dir: Path, replacing_an_install: bool, applied: bool,
                   base_vars: dict[str, str]) -> tuple[list[dict], list[str]]:
    """The put-back phases and the installed version's deferred restart commands, both empty
    unless a failed update was put back. An update whose replaced version cannot be dropped is put
    back too: the next start of the daemon would otherwise read it as cut off and undo it later."""
    if applied and _kept(plugin_dir):
        return [], []
    if not replacing_an_install:
        discard_failed_first_install(plugin_dir)
        return [], []
    rolled_back, deferred = roll_back_contained(plugin_dir, base_vars)
    return [rolled_back], deferred


def _kept(plugin_dir: Path) -> bool:
    try:
        keep_new_version(plugin_dir)
    except OSError:
        _log.exception("could not drop the version %s replaced", plugin_dir.name)
        return False
    return True


def discard_failed_first_install(plugin_dir: Path) -> None:
    """Take a failed FIRST install back off the printer, once it has been switched off.

    A first install that failed was never an install. Left on disk it is reported as a plugin at
    its version with a deactivated marker, which reads as a plugin the printer has and could switch
    back on. There is nothing to switch back on: it never applied, and reactivating it only fails
    the same way again.

    Its kept originals go with it. Switching the plugin off wrote them back over every file it
    patched first, so by the time this runs those files are already what they were before the
    plugin arrived and no copy of them is owed to the printer."""
    shutil.rmtree(plugin_dir, ignore_errors=True)


def restarted_put_back(plugin_root: Path, plugin_dir: Path, deferred: list[str],
                       vars: dict[str, str]) -> list[dict]:
    """The put-back version's services start again now, not at the next boot."""
    if not deferred:
        return []
    put_back_manifest = readable_manifest(plugin_dir) or {}
    try:
        restarted = restart_phases(plugin_root, deferred, vars,
                                   op_context(OperationKind.INSTALL, put_back_manifest))
    except Exception as failed:  # noqa: BLE001 - the version is back; only its restart failed
        _log.exception("could not restart the put-back version of %s", plugin_dir.name)
        return [_failed_phase(_PUT_BACK_RESTART_ID, _PUT_BACK_RESTART_LABEL, failed)]
    return [_as_put_back_restart(restart_phase) for restart_phase in restarted]


def _as_put_back_restart(restart_phase: dict) -> dict:
    if restart_phase["id"] != _SERVICES_RESTART_ID:
        return restart_phase
    return {**restart_phase, "id": _PUT_BACK_RESTART_ID, "label": _PUT_BACK_RESTART_LABEL}


def _failed_phase(phase_id: str, label: str, failed: Exception) -> dict:
    output = f"{type(failed).__name__}: {failed}"
    return phase(phase_id, label, [item(label, ok=False, output=output)])
