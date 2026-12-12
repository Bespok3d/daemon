# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Is a manifest's install section shaped the way the install reads it?

The print guard and the install read every section as a list, of objects or of command and path
strings, before any other check has looked at it. A section that is anything else (text, a single
object, null) or holds a stray value would crash them halfway, so the shape is checked first.
Only the sections and the type of their entries are checked here: an entry's own keys are read by
the step that uses them.
"""

_OBJECT_SECTIONS = (
    "place", "instrument", "service", "kmodule", "symlinks", "templates", "patches",
)
_TEXT_SECTIONS = ("start", "dirs", "restart", "data")


def _is_list_of(value: object, entry_type: type) -> bool:
    return isinstance(value, list) and all(isinstance(entry, entry_type) for entry in value)


def _malformed_sections(install: dict) -> list[str]:
    object_sections = [
        section for section in _OBJECT_SECTIONS
        if section in install and not _is_list_of(install[section], dict)
    ]
    text_sections = [
        section for section in _TEXT_SECTIONS
        if section in install and not _is_list_of(install[section], str)
    ]
    return [*object_sections, *text_sections]


def has_malformed_install(manifest: dict) -> bool:
    """True when the install section, one of its sections, or the manifest's stop commands are not
    the list the install reads."""
    if "stop" in manifest and not _is_list_of(manifest["stop"], str):
        return True
    if "install" not in manifest:
        return False
    install = manifest["install"]
    if not isinstance(install, dict):
        return True
    return bool(_malformed_sections(install))
