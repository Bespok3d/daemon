# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Unpacking a .b3 package: read its manifest and extract its file tree into a staged copy beside
the installed version. A .b3 is a zip of manifest.json plus the plugin's files; doc/ is
catalog-only and never deployed (printer space is at a premium).

unpack_package brackets the extraction with the safety checks that belong to it: refuse a package
this daemon is too old for, refuse one that does more than it asks permission for, refuse
mid-print, refuse a package that would not fit, and refuse a package that left out a file the
printer does not already hold as signed, all before a byte is written, then validate the plugin's
baked Python deps in the staged copy. Nothing touches the installed version: a refusal drops the
staged copy, and staging.swap_in puts a checked one in place.
"""

import json
import os
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from .baked_deps import reject_conflicting_dep_files, reject_unbaked_deps
from .carry import carry_installed_state, left_behind
from .extraction import write_members
from .integrity import (
    ESCAPING_MEMBER,
    UNDECLARED_MEMBER,
    IntegrityError,
)
from .members import (
    escaping_declared_paths,
    escaping_members,
    is_doc_member,
    undeclared_members,
)
from .pair_guard import guard_daemon_reaches_the_package_floor
from .partial_package import refuse_unbacked_left_out_files
from .permission_refusal import refuse_unlisted_permissions
from .plugin_dir import contained_plugin_dir
from .print_guard import guard_no_print_during_restart
from .settings_shape import refuse_malformed_settings
from .staged_update.staging import dropped_on_refusal, fresh_staged_dir
from .template_copies import template_sources
from .unpacked_size import refuse_package_that_does_not_fit
from .unreadable_install import refuse_unreadable_install


def read_manifest(package_path: Path) -> dict:
    with zipfile.ZipFile(package_path) as package_zip:
        return cast(dict, json.loads(package_zip.read("manifest.json")))


def _refuse_uncontained_package(
    plugin_dir: Path,
    archive_members: list[str],
    deployed_members: list[str],
    manifest_files: object,
) -> None:
    """Raise before a byte is written unless the package is fully declared and contained: an
    unsigned member the manifest never listed, an archive member whose path escapes the plugin dir,
    or a manifest files[] path that escapes it (apply_modes chmods those paths as root, so a `..`
    there aims that chmod outside the plugin dir even when no archive member does)."""
    plugin_id = plugin_dir.name
    undeclared = undeclared_members(archive_members, manifest_files)
    if undeclared:
        raise IntegrityError(plugin_id, UNDECLARED_MEMBER, undeclared)
    escaping = escaping_members(plugin_dir, deployed_members)
    if escaping:
        raise IntegrityError(plugin_id, ESCAPING_MEMBER, escaping)
    escaping_declared = escaping_declared_paths(plugin_dir, manifest_files)
    if escaping_declared:
        raise IntegrityError(plugin_id, ESCAPING_MEMBER, escaping_declared)


@dataclass(frozen=True)
class StagedPackage:
    """A package unpacked and checked beside the installed version, not yet in its place."""

    manifest: dict
    plugin_dir: Path
    staged_dir: Path
    file_count: int
    replacing_an_install: bool
    shipped: frozenset[str]


def unpack_package(plugin_root: Path, package_path: Path) -> StagedPackage:
    with zipfile.ZipFile(package_path) as package_zip:
        if "manifest.json" not in package_zip.namelist():
            raise ValueError("missing manifest.json")
        manifest = json.loads(package_zip.read("manifest.json"))
        guard_daemon_reaches_the_package_floor(manifest)
        # Checked before anything is measured against the plugin dir: the package names that
        # directory, so a name carrying a path would relocate the extraction and every member would
        # then land "inside" the relocated root.
        plugin_dir = contained_plugin_dir(plugin_root, manifest.get("name"))
        # Before the print guard, which reads every install section and variant list to find the
        # commands it gates.
        refuse_unreadable_install(plugin_dir.name, manifest)
        refuse_malformed_settings(plugin_dir.name, manifest)
        guard_no_print_during_restart(manifest)
        members = [name for name in package_zip.namelist() if not is_doc_member(name)]
        _refuse_uncontained_package(
            plugin_dir, package_zip.namelist(), members, manifest.get("files", []),
        )
        refuse_unlisted_permissions(plugin_dir.name, manifest)
        # Measured first: it reads only the zip's own directory, while the next check hashes every
        # kept file the package left out.
        refuse_package_that_does_not_fit(package_zip, plugin_root, members)
        refuse_unbacked_left_out_files(plugin_dir, members, manifest)
        staged_dir = fresh_staged_dir(plugin_root, plugin_dir)
        with dropped_on_refusal(staged_dir):
            _stage(package_zip, members, manifest, plugin_dir, staged_dir)
    return StagedPackage(manifest, plugin_dir, staged_dir, len(members), plugin_dir.is_dir(),
                         shipped_paths(members))


def shipped_paths(members: list[str]) -> frozenset[str]:
    """The paths the package's own files take in the plugin folder, which the carry leaves to it."""
    return frozenset(os.path.normpath(member) for member in members)


def _stage(
    package_zip: zipfile.ZipFile, members: list[str], manifest: dict, plugin_dir: Path,
    staged_dir: Path,
) -> None:
    """Unpack the package into its staged copy, bring over what the installed version keeps, and
    refuse a package whose Python dependencies were never baked into it."""
    _write_staged_copy(package_zip, members, staged_dir)
    if plugin_dir.is_dir():
        not_carried = left_behind(plugin_dir, manifest) | shipped_paths(members)
        carry_installed_state(plugin_dir, staged_dir, not_carried,
                              template_sources(manifest, members))
    _refuse_unbaked_dependencies(staged_dir)


def _write_staged_copy(package_zip: zipfile.ZipFile, members: list[str], staged_dir: Path) -> None:
    try:
        write_members(package_zip, staged_dir, members)
    except (zipfile.BadZipFile, OSError) as damage:
        raise ValueError(f"the package did not unpack: {damage}") from damage
    shutil.rmtree(staged_dir / "doc", ignore_errors=True)


def _refuse_unbaked_dependencies(staged_dir: Path) -> None:
    reject_conflicting_dep_files(staged_dir)
    reject_unbaked_deps(staged_dir)
