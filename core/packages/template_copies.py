# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The template sources an update carries from the installed version, copied instead of linked.

A partial package leaves out a template the printer already holds, and the carry would bring it
over as a hard link. Root renders a template only from a file with a single link (`templates.py`),
since a second link may be one the plugin's user made to any file on the printer. A carried link
always has its second name in the installed folder, so every left-out template would be refused.
Each one is copied instead, read as the installed version's own file.
"""

import os
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from .. import jinni_client
from ..intent import normalize_install
from .own_file import own_file_bytes
from .partial_package import left_out_paths
from .templates import open_folder_without_following

_COPY_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
_COPY_MODE = 0o644


def template_sources(new_manifest: dict, shipped: Iterable[str]) -> frozenset[str]:
    """The plugin-dir paths the new version renders its templates from. A package that leaves
    nothing out carries no template, so it never reaches the variant read."""
    if not left_out_paths(shipped, new_manifest):
        return frozenset()
    resolved_install = normalize_install(new_manifest.get("install", {}),
                                         jinni_client.variant_facts())
    return frozenset(os.path.normpath(str(template_def.get("from", "")))
                     for template_def in resolved_install["templates"])


def copy_carried_templates(plugin_dir: Path, staged_dir: Path, sources: frozenset[str]) -> None:
    for source in sources:
        _copy_if_left_out(plugin_dir, staged_dir, source)


def _copy_if_left_out(plugin_dir: Path, staged_dir: Path, source: str) -> None:
    """One the installed version does not hold as its own is not copied, and the render refuses
    it. The staged copy is written through folders opened without following a link, as a new file:
    one already there came with the package or an earlier carry."""
    installed_bytes = own_file_bytes(plugin_dir, source)
    if installed_bytes is None:
        return
    *folder_names, file_name = PurePosixPath(source).parts
    folder_fd = open_folder_without_following(staged_dir, folder_names)
    try:
        copy_fd = os.open(file_name, _COPY_FLAGS, _COPY_MODE, dir_fd=folder_fd)
    except FileExistsError:
        return
    finally:
        os.close(folder_fd)
    with open(copy_fd, "wb") as copy_stream:
        copy_stream.write(installed_bytes)
