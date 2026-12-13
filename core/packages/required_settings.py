# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The required-setting check: a plugin op is refused before anything is written when a setting
the manifest marks required has no value."""

from .errors import MissingSettingError
from .user_vars import declared_variables, user_setting_fields


def _is_required_form_field(field: dict) -> bool:
    # The app asks only for the fields a user may set, so a field the user cannot set is never
    # one it can refuse an install over (the app's requiredSettings, config/values.ts).
    user_can_set = field.get("userEditable") is not False
    return "key" in field and field.get("required") is True and user_can_set


def _required_setting_names(manifest: dict) -> list[str]:
    """Every setting the manifest marks required, once each. A manifest can mark one in either of
    two places, its `requires.variables` or the `config` fields the app shows as a form, and both
    mean the plugin cannot work without a value."""
    from_variables = [spec["name"] for spec in declared_variables(manifest) if spec.get("required")]
    from_setting_fields = [field["key"] for field in user_setting_fields(manifest)
                           if _is_required_form_field(field)]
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
