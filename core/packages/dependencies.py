# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plugin dependency graph: which installed plugins provide and require which services, and
who depends on or conflicts with whom. The order they are applied in lives in `.dependency_order`.

Reads the service model out of each manifest; the manifest IO itself lives in `.manifest`.
"""

from pathlib import Path

from .daemon_services import DAEMON_SERVICES
from .deactivation import DEACTIVATED_MARKER
from .manifest import installed_manifest_dirs, installed_manifests, readable_manifest


def provided_services(manifest: dict) -> list[str]:
    """Service names a manifest provides, in either the service-model or legacy flat form."""
    provides = manifest.get("provides", [])
    return [item["service"] if isinstance(item, dict) else item for item in provides]


def required_services(manifest: dict) -> list[str]:
    """Service names a manifest requires, from `require: [{service}]` or legacy `depends`.

    A legacy `depends` entry pins a version (`svc@>=1.0`); the service name is the part before `@`.
    """
    requires = manifest.get("require")
    if requires is not None:
        return [requirement["service"] for requirement in requires]
    legacy = [dependency.split("@")[0] for dependency in manifest.get("depends", [])]
    return [service for service in legacy if service != "base"]


def dependents_of(manifests: dict[str, dict], plugin_id: str) -> list[str]:
    """The plugins among `manifests` (by plugin id) that require a service the target provides."""
    provided = set(provided_services(manifests.get(plugin_id, {})))
    if not provided:
        return []
    return [other_id for other_id, manifest in manifests.items()
            if other_id != plugin_id and provided & set(required_services(manifest))]


def installed_dependents(plugin_root: Path, plugin_id: str) -> list[str]:
    """Installed plugins that depend on a service the target plugin provides. A manifest that
    cannot be read declares nothing, so it holds no removal back."""
    if not provided_services(readable_manifest(plugin_root / plugin_id) or {}):
        return []
    return dependents_of(installed_manifests(plugin_root), plugin_id)


def collect_removal_closure(plugin_root: Path, plugin_id: str, closure: list[str]) -> None:
    """Append a plugin and all its transitive installed dependents to `closure`, dependents first:
    every plugin that removing this one would take with it."""
    _walk_dependents(plugin_root, plugin_id, closure, set())


def _walk_dependents(plugin_root: Path, plugin_id: str, closure: list[str], seen: set[str]) -> None:
    """`seen` marks a plugin before its dependents are walked, so plugins that need each other's
    services end the walk instead of recursing forever."""
    seen.add(plugin_id)
    for dependent in installed_dependents(plugin_root, plugin_id):
        if dependent not in seen:
            _walk_dependents(plugin_root, dependent, closure, seen)
    if plugin_id not in closure:
        closure.append(plugin_id)


def services_the_printer_can_serve(plugin_root: Path, being_applied: frozenset[str]) -> set[str]:
    """Every service a requirement can be met by right now: what an installed, non-deactivated
    plugin provides, plus what this daemon build serves itself. The plugins named in
    `being_applied` are ignored (the packages this call is applying, whose freshly-unpacked dirs
    are already present and must not count as providers of what the call itself has yet to
    deliver). A torn manifest declares no service."""
    active = [
        plugin_dir for plugin_dir in installed_manifest_dirs(plugin_root)
        if plugin_dir.name not in being_applied and not (plugin_dir / DEACTIVATED_MARKER).exists()
    ]
    provided = {service for plugin_dir in active for service in provided_services(readable_manifest(plugin_dir) or {})}  # noqa: E501
    return provided | DAEMON_SERVICES


def unsatisfied_requirements(
    plugin_root: Path, plugin_id: str, manifest: dict, also_provided: frozenset[str] = frozenset(),
) -> list[str]:
    """The services a package requires that no installed, non-deactivated plugin provides.
    `also_provided` covers the batch case, where a sibling package supplies a required service."""
    available = services_the_printer_can_serve(plugin_root, frozenset([plugin_id])) | also_provided
    return sorted(service for service in required_services(manifest) if service not in available)


def installed_conflicts(plugin_root: Path, plugin_id: str, manifest: dict) -> list[str]:
    """Installed plugins that this package excludes, or that exclude this package."""
    declared = set(manifest.get("conflicts", []))
    others = [
        plugin_dir for plugin_dir in installed_manifest_dirs(plugin_root)
        if plugin_dir.name != plugin_id
    ]
    clashing = {
        plugin_dir.name for plugin_dir in others
        if plugin_dir.name in declared
        or plugin_id in (readable_manifest(plugin_dir) or {}).get("conflicts", [])
    }
    return sorted(clashing)
