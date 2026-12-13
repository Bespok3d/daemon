# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a switch or a dropdown means when nobody ever chose a value.

The app's form never shows such a field empty: a switch starts at its off value and a dropdown at
its first option (the app's typeDefault, data/plugin-vars/resolve.ts). An op with no form (an
update that adds the field, a recovery, a client that skips the form) must get the same value, or
the daemon refuses as missing a required setting the app considers answered. A field of any other
kind has no such value, so it is left out here (it starts empty), and so is a value that is not
plain text, a number or a switch state: written into a config file it would be gibberish.
"""

from collections.abc import Callable

from .settings_shape import named_setting_fields

_TOGGLE_OFF_WHEN_UNDECLARED = "false"
_PLAIN_VALUE_TYPES = (str, int, float)


def _toggle_value(field: dict) -> object:
    # An off value that is not plain says nothing a config file can hold, so it reads as undeclared.
    off_value = field.get("offValue")
    return off_value if isinstance(off_value, _PLAIN_VALUE_TYPES) else _TOGGLE_OFF_WHEN_UNDECLARED


def _select_value(field: dict) -> object:
    options = field.get("options")
    return options[0] if isinstance(options, list) and options else None


_VALUE_BY_KIND: dict[str, Callable[[dict], object]] = {
    "toggle": _toggle_value,
    "select": _select_value,
}


def _kind_value(field: dict) -> object:
    kind = field.get("type")
    if not isinstance(kind, str) or kind not in _VALUE_BY_KIND:
        return None
    value = _VALUE_BY_KIND[kind](field)
    return value if isinstance(value, _PLAIN_VALUE_TYPES) else None


def kind_defaults(manifest: dict) -> dict[str, object]:
    """Each switch and dropdown field's untouched value, keyed by setting name."""
    by_field = {field["key"]: _kind_value(field) for field in named_setting_fields(manifest)}
    return {key: value for key, value in by_field.items() if value is not None}
