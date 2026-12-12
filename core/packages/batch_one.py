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
from .deactivation import deactivate_plugin, finalize_install_outcome
from .errors import MissingSettingError
from .extraction import discard_if_first_install
from .file_drift import refuse_changed_package
from .installer import PhaseListener, apply_install_deferred
from .integrity import IntegrityError
from .staged_install import put_in_place
from .staging import dropped_on_refusal
from .user_vars import (
    persist_user_vars,
    refuse_missing_settings,
    with_declared_defaults,
    with_plugin_venv,
)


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
    or failed-phase apply deactivates it; either returns a failed result, so the rest of the batch
    still completes."""
    staged = unpack_package(plugin_root, package_path)
    plugin_id, plugin_dir = staged.manifest["name"], staged.plugin_dir
    settings = with_declared_defaults(staged.manifest, user_vars)
    full_vars = with_plugin_venv({**base_vars, **settings}, plugin_id)
    extract = phase("extract", "Unpack", [item(f"Extracted {staged.file_count} files", ok=True)])
    notify(extract)
    refusal = _refused_while_staged(staged, full_vars)
    if refusal is not None:
        return failed_result(plugin_id, refusal, [extract]), []
    retired = _put_in_place_contained(staged, base_vars, full_vars)
    if isinstance(retired, str):
        return failed_result(plugin_id, retired, [extract]), []
    notify(retired)
    try:
        persist_user_vars(plugin_dir, settings)
        phases, deferred = apply_install_deferred(
            plugin_root, plugin_dir, staged.manifest, full_vars, notify,
        )
    except Exception as exc:  # noqa: BLE001 - one plugin's apply error must NOT abort the batch
        reason = install_error(exc)
        deactivate_plugin(plugin_dir, full_vars, reason)
        discard_if_first_install(plugin_dir, staged.replacing_an_install)
        return failed_result(plugin_id, reason, [extract, retired]), []
    result = _settled_result(plugin_id, plugin_dir, full_vars, [extract, retired, *phases],
                             staged.replacing_an_install)
    return result, (deferred if result["ok"] else [])


def _settled_result(
    plugin_id: str,
    plugin_dir: Path,
    full_vars: dict[str, str],
    log: list[dict],
    replacing_an_install: bool,
) -> dict:
    """Settle a finished apply by its phase log: a plugin whose required phase failed is switched
    off, and one that failed on its FIRST install is taken back off the printer entirely."""
    finalize_install_outcome(plugin_dir, full_vars, log)
    ok = all(logged_phase["ok"] for logged_phase in log)
    if not ok:
        discard_if_first_install(plugin_dir, replacing_an_install)
    return {"plugin_id": plugin_id, "ok": ok, "skipped": False,
            "reason": "" if ok else "update phase failed", "log": log}
