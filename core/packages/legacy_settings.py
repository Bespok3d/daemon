# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Can an older-format entry be read off its unexpanded text?

The older-format classes read `$BESPOK3D_KLIPPER/x` as a link into Klipper's config and
`sh <own script> start $PORT` as a start of the plugin's own service. Both readings hold only while
the plugin's own settings leave those words alone. A setting the manifest names after a layout
variable replaces the layout path when the text is expanded, and a setting default nobody checks
can carry shell text into a command. The values a user types are checked when they arrive; the
defaults the manifest ships, and the value the printer fills in for a switch or a dropdown left
without one, are checked here, against the same rule.
"""

from bespok3d_contract import is_plain_setting_value, setting_as_text

from .user_vars import is_safe_setting_text, with_declared_defaults

_LAYOUT_PREFIX = "BESPOK3D"


def _declared_settings(manifest: dict) -> list[dict]:
    """The manifest's declared variables and user settings, read the way anyone may have written
    them: only the entries that are objects."""
    requires = manifest.get("requires")
    variables = requires.get("variables") if isinstance(requires, dict) else None
    config = manifest.get("config")
    entries = [
        *(variables if isinstance(variables, list) else []),
        *(config if isinstance(config, list) else []),
    ]
    return [entry for entry in entries if isinstance(entry, dict)]


def _shadows_layout(setting: dict) -> bool:
    names = [setting.get("name"), setting.get("key")]
    return any(isinstance(name, str) and name.startswith(_LAYOUT_PREFIX) for name in names)


def _ships_unsafe_default(setting: dict) -> bool:
    # A default that is not plain is never written anywhere: it counts as no default at all.
    declared_default = setting.get("default")
    if not is_plain_setting_value(declared_default):
        return False
    return not is_safe_setting_text(setting_as_text(declared_default))


def _fills_in_unsafe_value(manifest: dict) -> bool:
    filled_in = with_declared_defaults(manifest, {}).values()
    return not all(is_safe_setting_text(value) for value in filled_in)


def settings_keep_entries_readable(manifest: dict) -> bool:
    """False when a declared setting could change what an older-format entry points at or runs."""
    return not _fills_in_unsafe_value(manifest) and not any(
        _shadows_layout(setting) or _ships_unsafe_default(setting)
        for setting in _declared_settings(manifest)
    )
