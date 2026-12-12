# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The placements the printer refuses, judged from the manifests before a file lands.

Every placement class names a directory of its own, so a destination is its class plus the name the
file lands under. Two plugins claiming the same destination would each link over the other's file,
and removing either one would take the other's file with it, so the second one is refused.

A ui-module lands in the one flat directory the printer's web interface loads its modules from, so
it answers two more questions: the printer says it can host one, and the file carries the plugin's
own name, so no plugin can claim another's module. Its permission is asked like every other class's,
in `permission_refusal.py`.
"""

from pathlib import Path

from bespok3d_contract import coded_refusal

from ..conditions import well_formed_variants
from ..intent import placement_name
from .manifest import installed_manifest_dirs, readable_manifest

UI_MODULE_CLASS = "ui-module"
UI_MODULES_FLAG = "ui-modules"
UI_MODULE_SUFFIX = ".mjs"

Destination = tuple[str, str]


def placement_forms(place_entry: dict) -> list[dict]:
    """Every shape one place entry takes on some printer: each variant folded over the entry, the
    way `conditions.resolve_variants` folds it, or the entry itself when it carries none. This
    printer's facts are not asked: they change with a firmware update, and a destination a plugin
    could claim after that update is claimed now. A broken variant list yields only its variants:
    a new package carrying one is refused for it, and one already on the printer must not crash
    every other plugin's check."""
    base_entry = {key: value for key, value in place_entry.items() if key != "variants"}
    variants = place_entry.get("variants")
    if variants is None:
        return [base_entry]
    return [{**base_entry, **variant} for variant in well_formed_variants(variants)]


def _destination(placement: dict) -> Destination | None:
    """Where one placement lands, or None for an entry too malformed to land anywhere: the install
    itself refuses that one, and one bad manifest must not stop every other plugin's check."""
    placement_class = placement.get("class")
    if not isinstance(placement_class, str) or not (placement.get("name") or placement.get("src")):
        return None
    return placement_class, placement_name(placement)


def placement_destinations(manifest: dict) -> set[Destination]:
    """Every (class, file name) the plugin's `place` section can put on a printer."""
    place_entries = manifest.get("install", {}).get("place", [])
    destinations = {
        _destination(placement)
        for place_entry in place_entries
        for placement in placement_forms(place_entry)
    }
    return {destination for destination in destinations if destination is not None}


def _installed_holders(
    plugin_root: Path, replaced_ids: set[str], claimed: set[Destination],
) -> set[str]:
    """The installed plugins, deactivated ones included (their files stay), that claim one of
    these destinations. A plugin being replaced, by itself or by its update accepted earlier in the
    same batch, is judged by its new manifest, not by the one on the printer."""
    others = [
        plugin_dir for plugin_dir in installed_manifest_dirs(plugin_root)
        if plugin_dir.name not in replaced_ids
    ]
    return {
        plugin_dir.name for plugin_dir in others
        if claimed & placement_destinations(readable_manifest(plugin_dir) or {})
    }


def destination_holders(
    plugin_root: Path, plugin_id: str, manifest: dict, accepted: list[dict],
) -> list[str]:
    """The plugins already holding a destination this package would place: installed, or picked
    earlier in the same batch and accepted."""
    claimed = placement_destinations(manifest)
    siblings = {
        sibling["name"] for sibling in accepted
        if sibling["name"] != plugin_id and claimed & placement_destinations(sibling)
    }
    replaced_ids = {plugin_id} | {sibling["name"] for sibling in accepted}
    return sorted(_installed_holders(plugin_root, replaced_ids, claimed) | siblings)


def _ui_module_names(manifest: dict) -> set[str]:
    return {
        file_name for placement_class, file_name in placement_destinations(manifest)
        if placement_class == UI_MODULE_CLASS
    }


def ui_module_refusal(plugin_id: str, manifest: dict, printer_flags: set[str]) -> str | None:
    """The coded refusal the user is shown when this package's UI module cannot go on this
    printer, or None when it places none or places it as the printer accepts. The first broken rule
    wins."""
    module_names = _ui_module_names(manifest)
    if not module_names:
        return None
    expected_name = f"{plugin_id}{UI_MODULE_SUFFIX}"
    rules = [
        (
            UI_MODULES_FLAG in printer_flags,
            coded_refusal(
                "ui_modules_unsupported", {},
                "Web interface modules are not supported on this printer",
            ),
        ),
        (
            module_names == {expected_name},
            coded_refusal(
                "ui_module_misnamed", {"plugin": plugin_id, "module": expected_name},
                f"{plugin_id} must name its web interface module {expected_name}",
            ),
        ),
    ]
    return next((refusal for rule_holds, refusal in rules if not rule_holds), None)
