# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Config-only reconfigure: re-render an installed plugin's config templates from new user values
and restart its services, without re-applying files, symlinks, or patches.

Lighter than a reinstall (it relies on installs being idempotent), and split from the fresh-install
spine in `installer.py` so each op file stays one responsibility.
"""

from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from ..safety import OperationKind
from .manifest import manifest_at
from .ownership import fix_ownership
from .placement_vars import placement_vars
from .plugin_dir import contained_plugin_dir
from .print_guard import guard_no_print_during_restart
from .recovery import op_context, restart_phases
from .required_settings import refuse_missing_settings
from .settings_shape import refuse_malformed_settings
from .staged_update.staging import refuse_while_cut_off
from .start_commands import run_plugin_start_commands
from .templates import render_templates
from .untouched_blanks import persist_settings, reconfigured_settings


def run_reconfigure(
    plugin_root: Path,
    plugin_id: str,
    vars: dict[str, str],
    user_vars: dict[str, str],
) -> tuple[str, list[dict]]:
    """Re-render a plugin's config templates from new values and restart its services.

    Lighter than a reinstall: files, symlinks, and patches are left untouched; only the
    rendered config files change. Relies on installs being idempotent.
    """
    plugin_dir = contained_plugin_dir(plugin_root, plugin_id)
    refuse_while_cut_off(plugin_dir)
    if not (plugin_dir / "manifest.json").exists():
        raise ValueError(f"plugin {plugin_id!r} is not installed")
    manifest = manifest_at(plugin_dir)
    refuse_malformed_settings(plugin_id, manifest)
    guard_no_print_during_restart(manifest)

    settings = reconfigured_settings(plugin_dir, manifest, user_vars)
    full_vars = placement_vars(vars, settings.values, plugin_id)
    refuse_missing_settings(manifest, full_vars)
    install_spec = normalize_install(manifest.get("install", {}), jinni_client.variant_facts())
    persist_settings(plugin_dir, settings)
    rendered = render_templates(install_spec.get("templates", []), plugin_dir, full_vars)
    owned = fix_ownership(plugin_dir, manifest, full_vars)
    start_phase, deferred = run_plugin_start_commands(install_spec.get("start", []), full_vars)
    operation_context = op_context(OperationKind.RECONFIGURE, manifest)
    phases = [rendered, owned, start_phase]
    phases.extend(restart_phases(plugin_root, deferred, full_vars, operation_context))
    return plugin_id, phases
