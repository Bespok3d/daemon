# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a batch is going to do, settled before anything is written: the packages in the order they
will be applied, the vars each one gets, and the ones the printer already said it will not accept.
Split out of `batch.py` so the apply engine holds only the applying.
"""

from dataclasses import dataclass, field
from pathlib import Path

from .archive import read_manifest
from .dependencies import provided_services
from .dependency_order import order_by_dependency
from .pair_guard import guard_compatible_pair
from .print_guard import guard_batch_no_print
from .relations_shape import has_malformed_relations
from .unreadable_install import has_unreadable_install
from .user_vars import validate_user_vars

Spec = tuple[Path, dict]


@dataclass(frozen=True)
class BatchPlan:
    """One batch's inputs, which always travel together through the apply-and-restart engine: the
    shared base vars, the (path, manifest) specs in apply order, the per-plugin user vars, and the
    packages the printer already settled it will not accept (plugin id to the reason the user is
    shown). A refused package still travels with the plan so the plugins waiting on it can be told
    what they were waiting for."""

    base_vars: dict[str, str]
    specs: list[Spec]
    vars_by_id: dict[str, dict[str, str]]
    refused: dict[str, str] = field(default_factory=dict)
    unreadable: dict[Path, str] = field(default_factory=dict)

    def plugin_ids(self) -> frozenset[str]:
        return frozenset(manifest["name"] for _, manifest in self.specs)

    def providers_in_batch(self) -> dict[str, tuple[str, ...]]:
        """Which plugins in this same batch owe each service, so a plugin that never landed can be
        named to the plugins that needed it. Every provider is kept, not just one, so a service two
        packages both offer is only waited on while neither of them has landed."""
        return {
            service: tuple(
                manifest["name"] for _, manifest in self.specs
                if service in provided_services(manifest)
            )
            for _, offering in self.specs
            for service in provided_services(offering)
        }


class _UnusableManifestError(ValueError):
    """The package was read, but its manifest cannot be used to name or sort the plugin."""


def _readable_packages(package_paths: list[Path]) -> tuple[dict[Path, dict], dict[Path, str]]:
    """The manifest of every package the daemon can use, and the sentence shown for each one it
    cannot. A file that is not a package the daemon can use costs only itself: uploading it
    alongside five good plugins still installs those five, exactly as picking them one at a time
    would have. Each one is kept under its own upload, since two uploads may carry the same file
    name and a package that cannot be read cannot say its own name."""
    manifests: dict[Path, dict] = {}
    unreadable: dict[Path, str] = {}
    for package_path in package_paths:
        try:
            manifests[package_path] = _sortable_manifest(package_path)
        except _UnusableManifestError as unusable:
            unreadable[package_path] = f"package cannot be installed: {unusable}"
        except Exception as broken:  # noqa: BLE001 - an unreadable file costs only itself
            unreadable[package_path] = f"package could not be read: {broken}"

    return manifests, unreadable


def _sortable_manifest(package_path: Path) -> dict:
    """The package's manifest, refused when the batch could not name or sort it: every refusal
    names the plugin, and the dependency sort reads every picked package's ties to other plugins
    before any one package is judged."""
    manifest = read_manifest(package_path)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("name"), str):
        raise _UnusableManifestError("it does not name its plugin")
    if has_malformed_relations(manifest):
        raise _UnusableManifestError(
            "its lists of services, dependencies or conflicts are malformed")
    return manifest


def _rejected_settings(specs: list[Spec], vars_by_id: dict[str, dict[str, str]]) -> dict[str, str]:
    """The plugins whose user-supplied settings the printer will not take, with the same sentence a
    single install shows. One unusable value costs its own plugin and nothing else in the call."""
    rejected: dict[str, str] = {}
    for _, manifest in specs:
        plugin_id = manifest["name"]
        try:
            validate_user_vars(vars_by_id.get(plugin_id, {}))
        except ValueError as unusable_value:
            rejected[plugin_id] = str(unusable_value)

    return rejected


def plan_batch(
    base_vars: dict[str, str],
    package_paths: list[Path],
    vars_by_id: dict[str, dict[str, str]],
) -> BatchPlan:
    """Read each package's manifest and refuse the batch up front: on an incompatible daemon/jinni
    pair, or if any operation would run during a print. Shared by both batch entry points, so
    neither can skip either gate, and neither lets one unreadable package or one unusable setting
    cost the rest of the call.

    The packages are put in dependency order, providers before the plugins that need them, so the
    order the user happened to pick them in can never be the reason a plugin is left out."""
    guard_compatible_pair()
    manifests, unreadable = _readable_packages(package_paths)
    # A package whose install section cannot be read is left to its own refusal row: the print
    # guard reads those sections, and one bad package must not cost the whole batch.
    guard_batch_no_print([
        manifest for manifest in manifests.values() if not has_unreadable_install(manifest)
    ])
    ordered = order_by_dependency(list(manifests), manifests)
    specs = [(path, manifests[path]) for path in ordered]

    refused = _rejected_settings(specs, vars_by_id)

    return BatchPlan(base_vars, specs, vars_by_id, refused, unreadable)
