# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The settings an install, update or reconfigure applies, where a blank nobody chose gives way to a
default a newer version brings.

A setting left as it came, with nothing to start from, is saved empty by the app or the daemon. To
the user that field says "nothing set", so when a newer version declares a default for it the user
expects the default. An empty value the user chose, by clearing a value or a default, stays, as
does any value they typed. A sent empty value is nobody's choice when the setting was saved empty
by nobody before, or, for a setting not saved yet, when the form showed it empty.
"""

from pathlib import Path
from typing import NamedTuple

from .archive import StagedPackage
from .blank_record import load_untouched_blanks, persist_untouched_blanks
from .manifest import readable_manifest
from .user_vars import load_user_vars, persist_user_vars, with_declared_defaults


class PluginSettings(NamedTuple):
    values: dict[str, str]
    untouched_blanks: frozenset[str]


NOTHING_SAVED = PluginSettings({}, frozenset())


def applied_settings(staged: StagedPackage, supplied: dict[str, str]) -> PluginSettings:
    """What the staged package is applied with, from what its installed version saved."""
    if not staged.replacing_an_install:
        return settings_to_apply(NOTHING_SAVED, staged.manifest, supplied)
    installed = saved_settings(staged.plugin_dir, readable_manifest(staged.plugin_dir))
    return settings_to_apply(installed, staged.manifest, supplied)


def reconfigured_settings(
    plugin_dir: Path, manifest: dict, supplied: dict[str, str],
) -> PluginSettings:
    return settings_to_apply(saved_settings(plugin_dir, manifest), manifest, supplied)


def persist_settings(plugin_dir: Path, settings: PluginSettings) -> None:
    if not settings.values:
        return
    persist_user_vars(plugin_dir, settings.values)
    persist_untouched_blanks(plugin_dir, settings.untouched_blanks)


def saved_settings(plugin_dir: Path, installed_manifest: dict | None) -> PluginSettings:
    values = load_user_vars(plugin_dir)
    recorded = load_untouched_blanks(plugin_dir)
    if recorded is not None:
        return PluginSettings(values, recorded)
    return PluginSettings(values, _blanks_saved_before_the_record(values, installed_manifest))


def settings_to_apply(
    saved: PluginSettings, new_manifest: dict, supplied: dict[str, str],
) -> PluginSettings:
    """The supplied settings, each blank nobody chose left to the new version's starting value,
    with the record of the blanks nobody chose among the result."""
    new_start = with_declared_defaults(new_manifest, {})
    untouched_sent = frozenset(name for name, value in supplied.items()
                               if _is_untouched_blank(name, value, saved, new_start))
    chosen_settings = {name: value for name, value in supplied.items()
                       if name not in untouched_sent}
    values = with_declared_defaults(new_manifest, chosen_settings)
    untouched = frozenset(name for name, value in values.items()
                          if value == "" and name not in chosen_settings)
    return PluginSettings(values, untouched)


def _is_untouched_blank(
    name: str, value: str, saved: PluginSettings, new_start: dict[str, str],
) -> bool:
    if value != "" or name not in new_start:
        return False
    if name in saved.values:
        return name in saved.untouched_blanks
    return new_start[name] == ""


def _blanks_saved_before_the_record(
    values: dict[str, str], installed_manifest: dict | None,
) -> frozenset[str]:
    """Settings saved before the record kept no word on who wrote a blank. One the installed version
    starts empty is taken as left as it came; an installed manifest that cannot be read says
    nothing, so every blank stays the user's."""
    if installed_manifest is None:
        return frozenset()
    installed_start = with_declared_defaults(installed_manifest, {})
    return frozenset(name for name, value in values.items()
                     if value == "" and installed_start.get(name) == "")
