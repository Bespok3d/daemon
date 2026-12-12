# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading an install section the way a manifest written by anyone may hold it: only the entries
that are entries. Nothing validates a manifest before the checks read it, so they read through this
and never crash on a stray value."""


def section_entries(install: object, section: str) -> list[dict]:
    """The entries of one install section that are entries at all."""
    if not isinstance(install, dict):
        return []
    entries = install.get(section)
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]

