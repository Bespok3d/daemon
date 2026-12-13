# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The carry just before the swap brings the installed version's files as they are then.

Before, it skipped every name the staged copy already held, so a file the running service had
replaced by writing a new one under the same name went back to its old content at the swap.
"""

import os
from pathlib import Path

from core.packages.carry import carry_installed_state

SAVED = "var/state.json"
SHIPPED = "files/worker.py"


def _folders(tmp_path: Path) -> tuple[Path, Path]:
    plugin_dir = tmp_path / "installed"
    staged_dir = tmp_path / "staged"
    (plugin_dir / "var").mkdir(parents=True)
    (plugin_dir / SAVED).write_text("saved before staging\n")
    staged_dir.mkdir()
    return plugin_dir, staged_dir


def _replace_by_rename(plugin_dir: Path, relative_path: str, content: str) -> None:
    written = plugin_dir / f"{relative_path}.tmp"
    written.write_text(content)
    os.replace(written, plugin_dir / relative_path)


def test_a_file_the_service_replaced_since_staging_is_carried_again(tmp_path: Path) -> None:
    plugin_dir, staged_dir = _folders(tmp_path)
    carry_installed_state(plugin_dir, staged_dir, set(), frozenset())
    _replace_by_rename(plugin_dir, SAVED, "saved after staging\n")

    carry_installed_state(plugin_dir, staged_dir, set(), frozenset())

    assert (staged_dir / SAVED).read_text() == "saved after staging\n"
    assert (staged_dir / SAVED).stat().st_ino == (plugin_dir / SAVED).stat().st_ino


def test_a_file_the_package_shipped_stays_the_packages(tmp_path: Path) -> None:
    plugin_dir, staged_dir = _folders(tmp_path)
    for folder, content in [(plugin_dir, "installed\n"), (staged_dir, "from the package\n")]:
        (folder / SHIPPED).parent.mkdir(parents=True)
        (folder / SHIPPED).write_text(content)

    carry_installed_state(plugin_dir, staged_dir, {SHIPPED}, frozenset())

    assert (staged_dir / SHIPPED).read_text() == "from the package\n"
    assert (staged_dir / SAVED).read_text() == "saved before staging\n"
