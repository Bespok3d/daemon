# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A fresh single-plugin install: unpack a .b3, refuse it up front if it conflicts with or lacks a
required service, then apply its install (modes, dirs, templates, service scripts, symlinks,
patches, ownership, baked deps, start commands) through the shared phase runner
(`apply_install_deferred`, also used by the batched update in `updater.py`) and restart core
services live through the safety net. The config-only reconfigure is its sibling in
`reconfigurer.py`.

The orchestrator (`core/packages/__init__.py`) owns the plugin root and passes it in, so this
worker stays independent of where plugins live on disk.
"""

from collections.abc import Callable
from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from ..results import item, phase
from ..safety import OperationKind
from .archive import StagedPackage, unpack_package
from .install_refusals import refuse_staged
from .kmodules import generate_module_loaders, load_modules
from .ownership import fix_ownership
from .pair_guard import guard_compatible_pair
from .patch_ownership import ownership_phases
from .patches import apply_patches
from .placement import apply_modes, create_dirs, create_symlinks
from .placement_vars import placement_vars
from .python_deps import provision_deps_phases
from .recovery import op_context, restart_phases
from .services import generate_service_scripts
from .staged_update.staged_install import put_in_place
from .staged_update.staging import dropped_on_refusal
from .staged_update.update_outcome import finalized, kept_or_undone, restarted_put_back
from .start_commands import run_plugin_start_commands
from .templates import render_templates
from .untouched_blanks import PluginSettings, applied_settings, persist_settings

PhaseListener = Callable[[dict], None]


def _noop_phase(_phase: dict) -> None:
    return None


def _emit(finished_phase: dict, notify: PhaseListener) -> dict:
    """Append-and-announce: report a phase the moment it finishes so a watcher (the install-progress
    feed) sees it live, while still returning it for the final install log."""
    notify(finished_phase)
    return finished_phase


def apply_install_deferred(
    plugin_root: Path,
    plugin_dir: Path,
    manifest: dict,
    vars: dict[str, str],
    notify: PhaseListener = _noop_phase,
) -> tuple[list[dict], list[str]]:
    """Run a fresh install's file phases, announcing each as it finishes, and DEFER the core-service
    restart by returning its commands for the caller to run. Shared by install (live, restart now)
    and update_batch (silent, restart batched)."""
    raw_inst = manifest.get("install", {})
    inst = normalize_install(raw_inst, jinni_client.variant_facts())
    phases = [
        _emit(apply_modes(plugin_dir, manifest.get("files", [])), notify),
        _emit(create_dirs(inst["dirs"], vars), notify),
        _emit(render_templates(inst["templates"], plugin_dir, vars), notify),
        _emit(generate_service_scripts(raw_inst.get("service", []), plugin_dir, vars), notify),
        _emit(generate_module_loaders(raw_inst.get("kmodule", []), plugin_dir, vars), notify),
        _emit(create_symlinks(inst["symlinks"], plugin_dir, vars), notify),
    ]
    ownership_moves = ownership_phases(plugin_root, plugin_dir, inst["patches"], vars,
                                       lambda finished: _emit(finished, notify))
    phases.extend(ownership_moves)
    if not all(moved["ok"] for moved in ownership_moves):
        return phases, []
    phases.extend([
        _emit(apply_patches(inst["patches"], plugin_dir, vars), notify),
        _emit(fix_ownership(plugin_dir, manifest, vars), notify),
        _emit(load_modules(inst["module_loads"], inst["module_load_names"], vars), notify),
    ])
    phases.extend(_emit(dep_phase, notify) for dep_phase in provision_deps_phases(plugin_root, plugin_dir, vars))  # noqa: E501
    start_phase, deferred = run_plugin_start_commands(inst["start"], vars)
    phases.append(_emit(start_phase, notify))
    return phases, deferred


def _install_apply_phases(
    plugin_root: Path,
    plugin_dir: Path,
    manifest: dict,
    full_vars: dict[str, str],
    notify: PhaseListener,
) -> list[dict]:
    """Install's full phase run: apply the install live, then restart core services immediately
    through the safety net (a plugin that breaks Klipper/Moonraker is deactivated so the printer
    stays usable, the protection recover/OTA already had), announcing each restart phase live."""
    phases, deferred = apply_install_deferred(plugin_root, plugin_dir, manifest, full_vars, notify)
    ctx = op_context(OperationKind.INSTALL, manifest)
    phases.extend(_emit(restart_phase, notify) for restart_phase in restart_phases(plugin_root, deferred, full_vars, ctx))  # noqa: E501
    return phases


def run_install(
    plugin_root: Path,
    package_path: Path,
    vars: dict[str, str],
    user_vars: dict[str, str] | None = None,
    on_phase: PhaseListener | None = None,
) -> tuple[str, list[dict]]:
    guard_compatible_pair()
    staged = unpack_package(plugin_root, package_path)
    manifest = staged.manifest
    plugin_id: str = manifest["name"]
    with dropped_on_refusal(staged.staged_dir):
        settings = applied_settings(staged, user_vars or {})
        full_vars = placement_vars(vars, settings.values, plugin_id)
        refuse_staged(plugin_root, staged, full_vars)
        retired = put_in_place(staged, vars, full_vars)

    notify = on_phase or _noop_phase
    extract_items = [item(f"Extracted {staged.file_count} files", ok=True)]
    log: list[dict] = [_emit(phase("extract", "Unpack", extract_items), notify),
                       _emit(retired, notify)]
    log.extend(_applied_after_swap(plugin_root, staged, settings, full_vars, notify))
    log = finalized(staged.plugin_dir, full_vars, log)
    applied = all(logged_phase["ok"] for logged_phase in log)
    put_back, deferred = kept_or_undone(staged.plugin_dir, staged.replacing_an_install, applied,
                                        vars)
    restarted = restarted_put_back(plugin_root, staged.plugin_dir, deferred, vars)
    return plugin_id, [*log, *(_emit(undone, notify) for undone in [*put_back, *restarted])]


def _applied_after_swap(plugin_root: Path, staged: StagedPackage, settings: PluginSettings,
                        full_vars: dict[str, str], notify: PhaseListener) -> list[dict]:
    """The install's phases, where an error is one more failed phase: past the swap a raise would
    leave the new version half applied, while a failed phase is switched off and undone."""
    try:
        persist_settings(staged.plugin_dir, settings)
        return _install_apply_phases(plugin_root, staged.plugin_dir, staged.manifest, full_vars,
                                     notify)
    except Exception as failed:  # noqa: BLE001 - every error past the swap is undone, not raised
        output = f"{type(failed).__name__}: {failed}"
        return [_emit(phase("apply", "Apply", [item("Apply the new version", ok=False,
                                                    output=output)]), notify)]

