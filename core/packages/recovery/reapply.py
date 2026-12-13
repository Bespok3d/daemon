# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""OTA per-plugin re-apply: rebuild one installed plugin's effect on the system after an OTA wipe.

`recover_one` is the unit the orchestrator's `recover()` runs per plugin in dependency order: skip
if a dependency is unsatisfied, fail if a required setting is missing or the settings list cannot be
read, else re-apply the install through the shared install spine
(`installer.apply_install_deferred`, the same pipeline a fresh install and a batched update run) so
recovery cannot drift from install, deferring core-service restarts. A plugin that is skipped or
whose re-apply fails is deactivated, so the printer stays usable.

A file another plugin edited at runtime is reported in the result and does NOT stop the re-apply:
the tree on the printer is the only copy there is, so refusing it would cost the user a working
plugin and restore nothing. The app offers the reinstall that puts the plugin's own files back.
"""

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ...safety import OperationKind
from ..baseline import stock_copies
from ..deactivation import (
    RECOVERY_FAILURE_MARKER,
    clear_failure_markers,
    deactivate_plugin,
    load_failure_reason,
)
from ..dependencies import provided_services, required_services
from ..file_drift import changed_files
from ..left_out import skipped_result
from ..live_original import inside_a_recovery
from ..patch_handover import commit_patch_handover
from ..placement_vars import placement_vars
from ..required_settings import recovery_settings_failure
from ..settle_originals import settle_before_switch_off
from ..user_vars import load_user_vars, with_declared_defaults

# Same shape as installer.PhaseListener, declared here because importing installer at module top
# would hit it half-loaded (it imports this package).
PhaseAnnouncer = Callable[[dict], None]


def announce_nothing(_finished_phase: dict) -> None:
    return None


@dataclass
class ServiceLedger:
    """What recovery knows about services while it walks the plugins in dependency order: which are
    back up already, and which any installed plugin provides, switched off or not. A requirement
    that no installed plugin provides belongs to nothing here, so it never holds a re-apply back."""

    satisfied: set[str]
    provided_by_installed: set[str]

    def missing_for(self, manifest: dict) -> list[str]:
        """The services this plugin needs that an installed plugin gives but that are not back."""
        return [service for service in required_services(manifest)
                if service in self.provided_by_installed and service not in self.satisfied]


def _apply_plugin(plugin_dir: Path, manifest: dict, full_vars: dict[str, str],
                  announce_phase: PhaseAnnouncer) -> tuple[list[dict], list[str]]:
    # Function-local: installer imports the recovery package at module load, so importing
    # apply_install_deferred at module top would hit a partially-initialized installer and raise.
    from ..installer import apply_install_deferred

    kept_stock = stock_copies(plugin_dir)
    if kept_stock.exists():
        shutil.rmtree(kept_stock)
    with inside_a_recovery():
        return apply_install_deferred(plugin_dir.parent, plugin_dir, manifest, full_vars,
                                      announce_phase)


def recover_one(
    plugin_dir: Path,
    manifest: dict,
    services: ServiceLedger,
    vars: dict[str, str],
    announce_phase: PhaseAnnouncer = announce_nothing,
) -> tuple[dict, list[str]]:
    plugin_id = plugin_dir.name
    settings = with_declared_defaults(manifest, load_user_vars(plugin_dir))
    full_vars = placement_vars(vars, settings, plugin_id)
    precondition = _precondition_skip(plugin_dir, manifest, full_vars, services)
    if precondition is not None:
        return precondition

    edited = changed_files(plugin_dir, manifest)
    try:
        phase_log, deferred = _apply_plugin(plugin_dir, manifest, full_vars, announce_phase)
    except Exception as exc:  # noqa: BLE001 - one plugin's recover error must NOT abort the rest
        # printer-never-broken: deactivate just this plugin and report the real error in its result,
        # so recover completes for the others and the app shows what failed (not a bare 500).
        return record_failure(plugin_dir, vars, f"recover error: {type(exc).__name__}: {exc}",
                              {"error": str(exc)}, []), []
    if not all(phase["ok"] for phase in phase_log):
        reason = load_failure_reason(phase_log, OperationKind.RECOVER, plugin_id, "install phase failed")  # noqa: E501
        return record_failure(plugin_dir, vars, reason, {"phases": phase_log}, phase_log), []

    services.satisfied.update(provided_services(manifest))
    commit_patch_handover(plugin_dir, vars)
    clear_failure_markers(plugin_dir)
    recovered = {"plugin_id": plugin_id, "ok": True, "skipped": False, "reason": "",
                 "log": phase_log, "changed_files": edited}
    return recovered, deferred


def _precondition_skip(
    plugin_dir: Path, manifest: dict, full_vars: dict[str, str], services: ServiceLedger,
) -> tuple[dict, list[str]] | None:
    """A skip (a dependency another recovered plugin should provide is not satisfied) or a fail (a
    required setting is missing, or the settings list cannot be read), each switching the plugin
    off, or None to proceed with the re-apply. Neither re-applies, so the kept originals are
    settled first: after a firmware update they are the old firmware's files, and the switch-off
    writes them back."""
    plugin_id = plugin_dir.name
    missing_deps = services.missing_for(manifest)
    if missing_deps:
        reason = settle_before_switch_off(plugin_dir, full_vars,
                                          f"dependency not satisfied: {', '.join(missing_deps)}")
        # printer-never-broken: a plugin whose provider is not back cannot run, yet its config is
        # still wired in and stops the printer at every boot. Off, it waits to be installed again.
        deactivate_plugin(plugin_dir, full_vars, reason)
        return skipped_result(plugin_id, reason), []
    settings_failure = recovery_settings_failure(manifest, full_vars)
    if settings_failure:
        # printer-never-broken: settings recovery cannot read or supply leave the plugin unable to
        # finish its config, so it is switched off like every other recover failure instead of
        # staying wired on the printer half applied.
        failure_reason, marker = settings_failure
        reason = settle_before_switch_off(plugin_dir, full_vars, failure_reason)
        return record_failure(plugin_dir, full_vars, reason, marker, []), []
    return None


def record_failure(plugin_dir: Path, vars: dict[str, str], reason: str,
                   marker: dict, log: list[dict]) -> dict:
    """Mark a plugin's recover failed and deactivate it (so it is off the system but its files stay
    for a fixed version to revive), returning the failed result the orchestrator reports."""
    (plugin_dir / RECOVERY_FAILURE_MARKER).write_text(json.dumps(marker))
    deactivate_plugin(plugin_dir, vars, reason)
    return {"plugin_id": plugin_dir.name, "ok": False, "skipped": False, "reason": reason, "log": log}  # noqa: E501
