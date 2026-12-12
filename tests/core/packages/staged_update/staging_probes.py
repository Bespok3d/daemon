# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What a refused package leaves in staging, and what an update keeps aside there.

A package is unpacked beside the installed version, never into the plugin folder, so "the plugin
folder is not there" holds after every refusal and proves nothing. These probes look where a
refused package could actually leave something: the staging step itself, and the staged copy.
"""

from pathlib import Path

import pytest

from core.packages import archive
from core.packages.staged_update.staging import CUT_OFF_SLOTS, STAGED_DIR, staging_root


def _staging_is_a_failure(*_: object) -> Path:
    raise AssertionError("the package was staged before it was refused")


def refuse_staging(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make staging fail the test, for a refusal that must come before a byte is written."""
    monkeypatch.setattr(archive, "fresh_staged_dir", _staging_is_a_failure)


def staged_copy(plugin_root: Path, plugin_id: str) -> Path:
    return staging_root(plugin_root) / STAGED_DIR / plugin_id


def no_slot_left(plugin_root: Path) -> bool:
    """No version is kept aside any more: every update finished or was put right."""
    slot_dirs = [staging_root(plugin_root) / slot for slot in CUT_OFF_SLOTS]
    return not any(slot_dir.is_dir() and any(slot_dir.iterdir()) for slot_dir in slot_dirs)
