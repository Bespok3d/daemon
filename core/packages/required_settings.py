# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The required-setting check: a plugin op is refused before anything is written when a setting
the manifest marks required has no value."""

import math

from .errors import MissingSettingError
from .settings_shape import has_malformed_settings, named_setting_fields, named_variables


def marks_required(marker: object) -> bool:
    """Whether a manifest's `required` value asks for a value, read the way the app reads it
    (JavaScript truthiness): a "true" written as text counts, so the setting is asked for at
    install instead of the plugin failing later without it. Python's own truthiness differs on an
    empty list or object and on NaN, so it is spelled out."""
    if marker is None or marker is False or marker == "":
        return False
    if isinstance(marker, int | float):
        return marker != 0 and not math.isnan(marker)
    return True


def _required_setting_names(manifest: dict) -> list[str]:
    """Every setting the manifest marks required, once each. A manifest can mark one in either of
    two places, its `requires.variables` or the `config` fields the app shows as a form, and both
    mean the plugin cannot work without a value."""
    from_variables = [spec["name"] for spec in named_variables(manifest)
                      if marks_required(spec.get("required"))]
    from_setting_fields = [field["key"] for field in named_setting_fields(manifest)
                           if marks_required(field.get("required"))]
    return list(dict.fromkeys([*from_variables, *from_setting_fields]))


def missing_required_vars(manifest: dict, available: dict[str, str]) -> list[str]:
    return [name for name in _required_setting_names(manifest)
            if not available.get(name, "").strip()]


def refuse_missing_settings(manifest: dict, available: dict[str, str]) -> None:
    """Refuse the op when a required setting has no value, BEFORE anything is written. The install
    would otherwise succeed and hand Klipper a config line reading `$SPOOLMAN_SERVER`, which halts
    the firmware until the printer's own recovery peels the plugin back off."""
    missing = missing_required_vars(manifest, available)
    if missing:
        raise MissingSettingError(manifest["name"], missing)


def recovery_settings_failure(manifest: dict, available: dict[str, str]) -> tuple[str, dict] | None:
    """Why recovery cannot re-apply this plugin's settings, with the failure marker's contents, or
    None when every setting can be supplied. Settings the printer cannot read come first: their
    names are unknown, so whether one is missing cannot even be asked."""
    if has_malformed_settings(manifest):
        return ("malformed list of settings; its maker needs to fix the plugin",
                {"malformed_settings": True})
    missing = missing_required_vars(manifest, available)
    if not missing:
        return None
    return (f"missing required variable(s): {', '.join(missing)}; reinstall the plugin",
            {"missing_vars": missing})
