# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""User variables: rendering to text, validation, the $VAR expander, persistence, the per-plugin
venv var, and the manifest defaults. The required-setting check is in required_settings.

A plugin's install templates and commands interpolate `$NAME` values the user supplied at install
time. These are persisted next to the plugin so reconfigure, update, and recover can re-expand them.
"""

import json
import re
from pathlib import Path
from typing import cast

from bespok3d_contract import is_plain_setting_value, setting_as_text, starting_setting_text

from .. import python_env
from .plugin_dir import contained_plugin_dir
from .settings_shape import named_setting_fields, named_variables

# The comma is allowed for list-valued config (e.g. NOTIFY_EVENTS="complete,error,cancelled"). It is
# safe in the shell-interpolated `install.start` commands: a bare comma is not a metacharacter, and
# brace expansion (its only special use) needs `{`/`}`, which this allowlist already blocks.
# An empty value matches: whether a blank is allowed is the manifest's call
# (required_settings.refuse_missing_settings).
_SAFE_VAR_RE = re.compile(r'[A-Za-z0-9 .,\-:/_@]*')
_SAFE_VAR_ALLOWED = "letters, numbers, spaces, and . , - : / _ @"

USER_VARS_FILE = "user_vars.json"


def user_vars_as_text(supplied: dict[str, object]) -> dict[str, str]:
    """The text form of the values a client sent, which is the only form anything downstream sees.

    A setting is substituted into config text, so it ends up as text whatever it started as. A
    manifest declares a field's type, and a `number` field's value of 5 or a `toggle` field's value
    of true is JSON's own way of writing what those field types mean, so both arrive unquoted and
    both are accepted here rather than refused at the door. Anything the daemon cannot write into a
    config file lands on validate_user_vars, which names the setting the user has to fix.
    """
    return {key: _supplied_as_text(value) for key, value in supplied.items()}


def _supplied_as_text(value: object) -> str:
    # A whole number a client sends is exact in Python's JSON reader, so it keeps every digit. A
    # list or an object still becomes text, so the validator can refuse it by the setting's name.
    if value is None or isinstance(value, str | float | bool):
        return setting_as_text(value)
    return str(value)


def is_safe_setting_text(value: str) -> bool:
    return bool(_SAFE_VAR_RE.fullmatch(value))


def validate_user_vars(user_vars: dict[str, str]) -> None:
    for key, value in user_vars.items():
        if not is_safe_setting_text(value):
            raise ValueError(f"Variable {key!r} allows only {_SAFE_VAR_ALLOWED}. Got: {value!r}")


def expand(template: str, vars: dict[str, str]) -> str:
    expanded = template
    for key in sorted(vars, key=len, reverse=True):
        expanded = expanded.replace(f"${key}", vars[key])
    return expanded


def with_layout_winning(layout: dict[str, str], settings: dict[str, str]) -> dict[str, str]:
    """The expansion table for a plugin: its settings, with the printer's layout over them.

    The layout says where the printer keeps its files, and a setting is something a client sent. A
    setting named like a layout variable would move where files are written, so the layout wins."""
    return {**settings, **layout}


def persist_user_vars(plugin_dir: Path, user_vars: dict[str, str]) -> None:
    if not user_vars:
        return
    (plugin_dir / USER_VARS_FILE).write_text(json.dumps(user_vars))


def load_user_vars(plugin_dir: Path) -> dict[str, str]:
    path = plugin_dir / USER_VARS_FILE
    if not path.exists():
        return {}
    return cast(dict[str, str], json.loads(path.read_text()))


def with_plugin_venv(vars: dict[str, str], plugin_id: str) -> dict[str, str]:
    """Expose the deterministic per-plugin venv path as $PLUGIN_VENV for service commands. The id is
    contained first: this value is expanded into commands the printer runs as root."""
    venv_root = python_env.plugin_venv_root(vars.get("BESPOK3D", ""))
    return {**vars, python_env.PLUGIN_VENV_VAR: str(contained_plugin_dir(venv_root, plugin_id))}


def declared_setting_names(manifest: dict) -> list[str]:
    """Every setting name this version of the plugin knows: its config fields and its variables."""
    field_keys = {field["key"] for field in named_setting_fields(manifest)}
    variable_names = {spec["name"] for spec in named_variables(manifest)}
    return sorted(field_keys | variable_names)


def _user_setting_defaults(manifest: dict) -> dict[str, str]:
    # A required setting's default counts like any other: the app's form starts from it, so an op
    # with no form gets the same value. Only a required setting that starts empty is refused.
    return {field["key"]: starting_setting_text(field) for field in named_setting_fields(manifest)}


def _variable_defaults(manifest: dict, setting_defaults: dict[str, str]) -> dict[str, str]:
    # A default that is missing, null or not plain says nothing, so a value the setting already
    # starts at stands, as in the app; a variable with no setting behind it starts empty.
    declared = {spec["name"]: spec.get("default") for spec in named_variables(manifest)}
    plain_defaults = {name: setting_as_text(value) for name, value in declared.items()
                      if is_plain_setting_value(value)}
    unset = {name: "" for name in declared
             if name not in plain_defaults and name not in setting_defaults}
    return {**unset, **plain_defaults}


def with_declared_defaults(manifest: dict, supplied: dict[str, str]) -> dict[str, str]:
    """The settings an op actually applies: what the client sent, plus the manifest's own default
    for every setting the client did not send at all.

    A manifest that declares a default is stating what the plugin does when the user says nothing
    about that setting, so a client that omits it must get that value. Without this the omitted
    name is in no expansion table, and the config file keeps the literal `$NAME` text. A setting
    with no declared default gets the value the app's form starts it at: a switch its off value, a
    dropdown its first option, anything else an empty value.

    The user-facing `config` fields count too: a plugin update that adds one finds saved settings
    without it (recover, update), and an app that read an older catalog entry never sends it.

    A name the client DID send keeps the value it sent, empty string included: clearing a field is
    the user saying something, not the user saying nothing. An install, update or reconfigure first
    drops an empty value nobody chose, so a newer version's default fills it (untouched_blanks)."""
    setting_defaults = _user_setting_defaults(manifest)
    variable_defaults = _variable_defaults(manifest, setting_defaults)
    return {**setting_defaults, **variable_defaults, **supplied}
