# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Can the printer read a plugin's list of settings?

A manifest declares its settings in two lists: `requires.variables`, each entry named by `name`,
and the `config` form fields, each named by `key`. A list left out, or null, is an empty list. A
list that is not a list, an entry that is not an object, or an entry with no usable name leaves a
setting nobody can address, so such a package is refused in plain words before a file lands.
Reading one never crashes: a malformed manifest already on the printer gets only that plugin
switched off at recovery, never stopping the others.
"""

from .errors import PlacementError

_VARIABLE_NAME = "name"
_FIELD_NAME = "key"
_UNREADABLE_HOLDER = object()


def _declared_list(holder: object, list_name: str) -> object:
    if holder is None:
        return []
    if not isinstance(holder, dict):
        return _UNREADABLE_HOLDER
    entries = holder.get(list_name)
    return [] if entries is None else entries


def _raw_variables(manifest: dict) -> object:
    return _declared_list(manifest.get("requires"), "variables")


def _raw_setting_fields(manifest: dict) -> object:
    return _declared_list(manifest, "config")


def _is_named(entry: object, name_field: str) -> bool:
    if not isinstance(entry, dict):
        return False
    name = entry.get(name_field)
    return isinstance(name, str) and bool(name.strip())


def _named_entries(entries: object, name_field: str) -> list[dict]:
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if _is_named(entry, name_field)]


def _is_malformed_list(entries: object, name_field: str) -> bool:
    if not isinstance(entries, list):
        return True
    return len(_named_entries(entries, name_field)) != len(entries)


def named_variables(manifest: dict) -> list[dict]:
    """The `requires.variables` entries that carry a usable name."""
    return _named_entries(_raw_variables(manifest), _VARIABLE_NAME)


def named_setting_fields(manifest: dict) -> list[dict]:
    """The `config` form fields that carry a usable key."""
    return _named_entries(_raw_setting_fields(manifest), _FIELD_NAME)


def has_malformed_settings(manifest: dict) -> bool:
    """True when either settings list holds something the printer cannot read as a named setting."""
    return (_is_malformed_list(_raw_variables(manifest), _VARIABLE_NAME)
            or _is_malformed_list(_raw_setting_fields(manifest), _FIELD_NAME))


def malformed_settings_refusal(plugin_id: str, manifest: dict) -> str | None:
    """The sentence the user is shown when the plugin's settings cannot be read, or None."""
    if not has_malformed_settings(manifest):
        return None
    return (
        f"{plugin_id} has a malformed list of settings, so the printer cannot use it. "
        "Its maker needs to fix the plugin."
    )


def refuse_malformed_settings(plugin_id: str, manifest: dict) -> None:
    """Raise before anything is written for a plugin whose settings the printer cannot read."""
    refusal = malformed_settings_refusal(plugin_id, manifest)
    if refusal:
        raise PlacementError(refusal)
