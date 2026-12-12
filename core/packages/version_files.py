# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The files one version of a plugin put in its own folder: what its package shipped, the config
its templates rendered and the boot scripts the daemon wrote for it.

Everything else in a plugin's folder belongs to the plugin as it runs (its settings, its stock
originals, its wiring record, the data it saved), and an update keeps it.
"""

from pathlib import Path, PurePosixPath

from .. import jinni_client
from ..intent import normalize_install
from .init_scripts import boot_script_sources
from .members import UNLISTED_BY_CONSTRUCTION, declared_paths


def files_of_version(plugin_dir: Path, manifest: dict) -> set[str]:
    """Paths relative to the plugin folder, tidied the way a folder walk spells them."""
    raw_install = manifest.get("install", {})
    shipped = declared_paths(manifest.get("files", [])) | UNLISTED_BY_CONSTRUCTION
    written = _rendered_configs(raw_install) | boot_script_sources(plugin_dir, raw_install)
    return {str(PurePosixPath(path)) for path in shipped | written}


def _rendered_configs(raw_install: dict) -> set[str]:
    """A manifest whose install section no longer resolves rendered nothing this daemon can name;
    its rendered files are then kept like any other file the plugin wrote."""
    try:
        templates = normalize_install(raw_install, jinni_client.variant_facts())["templates"]
    except ValueError:
        return set()
    return {template["to"] for template in templates}
