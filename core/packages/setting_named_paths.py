# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Patched files whose path is built from a setting: a kept copy of one is checkable only when
that setting has a value."""

from ..intent import normalize_install
from .required_settings import missing_required_vars
from .user_vars import expand

_SETTING_PROBE = "a value no setting holds"


def refuse_files_named_by_a_missing_setting(manifest: dict, settings: dict[str, str],
                                            facts: dict[str, str]) -> None:
    """A patched file whose path is built from a setting that has no value cannot be found, so its
    copy cannot be checked. A reinstall would patch that copy, maybe an old firmware's file."""
    templates = [patch_def["file"]
                 for patch_def in normalize_install(manifest.get("install", {}), facts)["patches"]]
    missing = missing_required_vars(manifest, settings)
    naming = [name for name in missing if _names_setting(templates, settings, name)]
    if naming:
        raise ValueError(f"a patched file is named by a missing setting: {', '.join(naming)}")


def _names_setting(templates: list[str], settings: dict[str, str], setting_name: str) -> bool:
    """Whether the setting's value ends up in a path. Expanding with and without a value for it
    tells, where a plain text search would also match a longer setting's name it is the start of."""
    with_the_setting = {**settings, setting_name: _SETTING_PROBE}
    return any(expand(template, with_the_setting) != expand(template, settings)
               for template in templates)
