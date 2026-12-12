# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A package whose per-printer variant list is not a list of variants is refused before a file
lands.

A place or instrument entry's `variants` holds the per-printer forms of that entry, each a set of
fields folded over it. Anything else (text, a single object, a list holding something other than
variants) would crash the variant engine halfway through an install, so the package is refused in
plain words instead, and in a batch it costs only itself. A manifest already on the printer is read
as far as its list holds, so one bad manifest there never stops another plugin's checks.
"""

from ..conditions import VARIANT_SECTIONS, well_formed_variants
from .errors import PlacementError
from .install_sections import section_entries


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


def variant_list_refusal(plugin_id: str, manifest: dict) -> str | None:
    """The sentence the user is shown when one of the plugin's variant lists is broken, or None."""
    if not has_broken_variant_list(manifest):
        return None
    return (
        f"{plugin_id} has a broken list of printer-specific versions of its files, so it cannot be "
        "installed. Its maker needs to fix the plugin."
    )


def refuse_broken_variant_lists(plugin_id: str, manifest: dict) -> None:
    """Raise before unpacking a package whose variant list the printer cannot read."""
    refusal = variant_list_refusal(plugin_id, manifest)
    if refusal:
        raise PlacementError(refusal)
