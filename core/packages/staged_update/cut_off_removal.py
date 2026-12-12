# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A removal is refused while it would take a plugin whose update a cut stopped part way, or a
service such an update needs.

A cut between the put-back's two renames leaves a plugin only in its slots, with no installed
folder, so the installed plugins alone do not show it depends on what is being removed. The next
start would bring it back without the plugin it needs.
"""

from pathlib import Path

from ..dependencies import provided_services, required_services
from ..manifest import readable_manifest
from .staging import CUT_OFF_SLOTS, cut_off_plugin_names, refuse_while_cut_off, staging_root


def refuse_removal_while_cut_off(plugin_root: Path, removed_plugins: list[str]) -> None:
    removed_services = {
        service for plugin_name in removed_plugins
        for service in provided_services(readable_manifest(plugin_root / plugin_name) or {})
    }
    needing = [plugin_name for plugin_name in cut_off_plugin_names(plugin_root)
               if _slots_need(plugin_root, plugin_name, removed_services)]
    for plugin_name in [*removed_plugins, *needing]:
        refuse_while_cut_off(plugin_root / plugin_name)


def _slots_need(plugin_root: Path, plugin_name: str, removed_services: set[str]) -> bool:
    """Either version in the slots counts: the put-right keeps one of them."""
    slots = [staging_root(plugin_root) / slot_kind / plugin_name for slot_kind in CUT_OFF_SLOTS]
    slot_manifests = [readable_manifest(slot) for slot in slots if slot.is_dir()]
    return any(removed_services & set(required_services(manifest or {}))
               for manifest in slot_manifests)
