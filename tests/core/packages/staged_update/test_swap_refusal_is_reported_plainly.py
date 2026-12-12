# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An update whose installed version cannot be moved aside is refused with a plain reason, and the
installed version stays where it was.

Before, only a refused move of the new version was turned into a reason. A refused move of the
installed version reached the user as a raw system error.
"""

from pathlib import Path

import pytest

from core.packages.staged_update.staging import swap_in

_REAL_RENAME = Path.rename


def _installed_version_held_in_place(moved: Path, target: Path) -> Path:
    if moved.name == "spool-worker":
        raise PermissionError(13, "Permission denied", str(moved))
    return _REAL_RENAME(moved, target)


def test_an_installed_version_that_cannot_move_aside_refuses_the_swap_plainly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    plugin_dir = tmp_path / "plugins" / "spool-worker"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text("installed")
    staged_dir = tmp_path / "staged"
    staged_dir.mkdir()
    monkeypatch.setattr(Path, "rename", _installed_version_held_in_place)

    with pytest.raises(ValueError, match="could not take the installed one's place"):
        swap_in(staged_dir, plugin_dir)

    assert (plugin_dir / "manifest.json").read_text() == "installed"
