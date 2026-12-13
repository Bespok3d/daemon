# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One package's turn inside a batch: stage it, check it, put it in place, settle the config it will
be applied with, run its install phases and defer its restart.

A failure here is contained to this plugin (recover_one's pattern), so the rest of the batch still
completes. The loop that calls this, and the single restart at the end, live in `batch.py`.
"""

from pathlib import Path

from ..results import item, phase
from .archive import StagedPackage, unpack_package
from .batch_rows import failed_result, install_error, refusal_reason
from .deactivation import deactivate_plugin
from .errors import MissingSettingError
from .file_drift import refuse_changed_package
from .installer import PhaseListener, apply_install_deferred
from .integrity import IntegrityError
from .placement_vars import placement_vars
from .required_settings import refuse_missing_settings
from .staged_update.staged_install import put_in_place
from .staged_update.staging import dropped_on_refusal
from .staged_update.update_outcome import finalized, kept_or_undone
from .untouched_blanks import PluginSettings, applied_settings, persist_settings


def _refused_while_staged(staged: StagedPackage, full_vars: dict[str, str]) -> str | None:
    """Why the package is declined, checked while it is only staged, or None. A package whose
    contents belie its manifest, or that arrived without a value it says it needs, is dropped and
    leaves the installed version exactly as it was."""
    try:
        with dropped_on_refusal(staged.staged_dir):
            refuse_missing_settings(staged.manifest, full_vars)
            refuse_changed_package(staged.staged_dir, staged.manifest)
    except (IntegrityError, MissingSettingError) as refused_package:
        return refusal_reason(refused_package)
    return None


def _put_in_place_contained(
    staged: StagedPackage, base_vars: dict[str, str], full_vars: dict[str, str],
) -> dict | str:
    """The dropped-links phase once the new version is in place, or why it is not: a failure
    before the swap leaves the installed version where it was and fails only this plugin."""
    try:
        with dropped_on_refusal(staged.staged_dir):
            return put_in_place(staged, base_vars, full_vars)
    except Exception as exc:  # noqa: BLE001 - one plugin's failed swap must NOT abort the batch
        return install_error(exc)


def apply_one(
    plugin_root: Path,
    base_vars: dict[str, str],
    package_path: Path,
    user_vars: dict[str, str],
    notify: PhaseListener,
) -> tuple[dict, list[str]]:
    """Apply one package's install, deferring its restart. A failure is contained to this plugin
    (recover_one's pattern): a refused package leaves the installed version as it was, and a raised
    or failed-phase apply puts it back; either returns a failed result, so the rest of the batch
    still completes."""
    staged = unpack_package(plugin_root, package_path)
    plugin_id, plugin_dir = staged.manifest["name"], staged.plugin_dir
    settings = applied_settings(staged, user_vars)
    full_vars = placement_vars(base_vars, settings.values, plugin_id)
    extract = phase("extract", "Unpack", [item(f"Extracted {staged.file_count} files", ok=True)])
    notify(extract)
    retired = _swapped_in(staged, base_vars, full_vars)
    if isinstance(retired, str):
        return failed_result(plugin_id, retired, [extract]), []
    notify(retired)
    applied = _applied_phases(plugin_root, staged, settings, full_vars, notify)
    if isinstance(applied, str):
        return _undone(staged, applied, [extract, retired], base_vars, notify)
    phases, deferred = applied
    log = finalized(plugin_dir, full_vars, [extract, retired, *phases])
    if not all(logged_phase["ok"] for logged_phase in log):
        return _undone(staged, "update phase failed", log, base_vars, notify)
    ok_row = {"plugin_id": plugin_id, "ok": True, "skipped": False, "reason": "", "log": log}
    return ok_row, deferred


def _swapped_in(
    staged: StagedPackage, base_vars: dict[str, str], full_vars: dict[str, str],
) -> dict | str:
    """The dropped-links phase once the new version is in place, or why it is not."""
    refusal = _refused_while_staged(staged, full_vars)
    if refusal is not None:
        return refusal
    return _put_in_place_contained(staged, base_vars, full_vars)


def _applied_phases(
    plugin_root: Path,
    staged: StagedPackage,
    settings: PluginSettings,
    full_vars: dict[str, str],
    notify: PhaseListener,
) -> tuple[list[dict], list[str]] | str:
    """The install phases and their deferred restarts, or why the apply raised. A raised apply is
    switched off here, so nothing of it stays wired before it is put back or taken off."""
    try:
        persist_settings(staged.plugin_dir, settings)
        return apply_install_deferred(
            plugin_root, staged.plugin_dir, staged.manifest, full_vars, notify,
        )
    except Exception as exc:  # noqa: BLE001 - one plugin's apply error must NOT abort the batch
        reason = install_error(exc)
        deactivate_plugin(staged.plugin_dir, full_vars, reason)
        return reason


def _undone(
    staged: StagedPackage,
    reason: str,
    log: list[dict],
    base_vars: dict[str, str],
    notify: PhaseListener,
) -> tuple[dict, list[str]]:
    """A failed first install comes off the printer, and a failed update puts the installed version
    back at once; its restart joins the batch's single restart. A plugin that worked keeps its
    replaced version until that restart has judged it (`batch_updates.py`)."""
    put_back, put_back_restarts = kept_or_undone(
        staged.plugin_dir, staged.replacing_an_install, False, base_vars,
    )
    for put_back_phase in put_back:
        notify(put_back_phase)
    return failed_result(staged.manifest["name"], reason, [*log, *put_back]), put_back_restarts
