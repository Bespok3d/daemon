# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A package whose install section the printer cannot read is refused before a file lands.

Two shapes crash the install halfway instead: a section that is not the list the install reads
(`install_shape.py`), and a place or instrument entry whose `variants`, the per-printer forms of
that entry, is anything but a list of variants. Either is refused in plain words, and in a batch it
costs only itself. A manifest already on the printer is read as far as its list holds, so one bad
manifest there never stops another plugin's checks.
"""

from bespok3d_contract import coded_refusal

from ..conditions import VARIANT_SECTIONS, well_formed_variants
from .errors import PlacementError
from .install_sections import section_entries
from .install_shape import has_malformed_install


def _has_broken_variant_list(entry: dict) -> bool:
    variants = entry.get("variants")
    if variants is None:
        return False
    return not isinstance(variants, list) or len(well_formed_variants(variants)) != len(variants)


def has_broken_variant_list(manifest: dict) -> bool:
    """True when any place or instrument entry carries a variant list the printer cannot read."""
    install = manifest.get("install")
    entries = [
        entry for section in VARIANT_SECTIONS for entry in section_entries(install, section)
    ]
    return any(_has_broken_variant_list(entry) for entry in entries)


def has_unreadable_install(manifest: dict) -> bool:
    """True when the printer cannot read the plugin's install section as the install reads it."""
    return has_malformed_install(manifest) or has_broken_variant_list(manifest)


def unreadable_install_refusal(plugin_id: str, manifest: dict) -> str | None:
    """The coded refusal the user is shown when the plugin's install section cannot be read, or
    None."""
    if not has_unreadable_install(manifest):
        return None
    sentence = (
        f"{plugin_id} has a malformed install list, so it cannot be installed. "
        "Its maker needs to fix the plugin."
    )
    return coded_refusal("unreadable_install", {"plugin": plugin_id}, sentence)


def refuse_unreadable_install(plugin_id: str, manifest: dict) -> None:
    """Raise before unpacking a package whose install section the printer cannot read."""
    refusal = unreadable_install_refusal(plugin_id, manifest)
    if refusal:
        raise PlacementError(refusal)
