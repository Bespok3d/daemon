# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The reasons a single install is declined before a single file is placed.

A refusal is not a failed install: the package was understood and rejected, so the printer must end
up exactly as it was. Each check raises while the package is still only staged, and dropping the
staged copy is all the cleanup a refusal owes.
"""

from pathlib import Path

from .. import jinni_client
from ..intent import normalize_install
from .archive import StagedPackage
from .dependencies import installed_conflicts, unsatisfied_requirements
from .errors import ConflictError, PlacementError, RequirementError
from .file_drift import refuse_changed_package
from .placement_refusals import destination_holders, ui_module_refusal
from .runas_refusal import runas_refusal
from .user_vars import refuse_missing_settings


def refuse_staged(plugin_root: Path, staged: StagedPackage, full_vars: dict[str, str]) -> None:
    """Every reason to decline the package, checked while it is only staged: a refusal then leaves
    the installed version, its settings and its links exactly as they were."""
    plugin_id: str = staged.manifest["name"]
    refuse_unmet_dependencies(plugin_root, plugin_id, staged.manifest)
    refuse_unsafe_placements(plugin_root, plugin_id, staged.manifest)
    refuse_missing_settings(staged.manifest, full_vars)
    refuse_changed_package(staged.staged_dir, staged.manifest)
    # Raises on an install section no printer can apply, which would otherwise fail after the swap.
    normalize_install(staged.manifest.get("install", {}), jinni_client.variant_facts())


def refuse_unmet_dependencies(plugin_root: Path, plugin_id: str, manifest: dict) -> None:
    """A plugin that collides with an installed one, or one whose required service is absent."""
    conflicts = installed_conflicts(plugin_root, plugin_id, manifest)
    if conflicts:
        raise ConflictError(plugin_id, conflicts)
    missing = unsatisfied_requirements(plugin_root, plugin_id, manifest)
    if missing:
        raise RequirementError(plugin_id, missing)


def refuse_unsafe_placements(plugin_root: Path, plugin_id: str, manifest: dict) -> None:
    """A plugin placing a file another plugin already placed, a web interface module the printer
    does not accept, or a service asking for a user the printer cannot give it."""
    holders = destination_holders(plugin_root, plugin_id, manifest, accepted=[])
    if holders:
        raise ConflictError(plugin_id, holders)
    printer_flags = jinni_client.capability_flags()
    refusal = (
        ui_module_refusal(plugin_id, manifest, printer_flags)
        or runas_refusal(plugin_id, manifest, printer_flags)
    )
    if refusal:
        raise PlacementError(refusal)
