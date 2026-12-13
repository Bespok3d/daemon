# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The files the daemon rewrites in place while it installs are copied into the new version, not
hard-linked: a hard link would let the new version's install rewrite the kept installed version's
settings, wiring record and stock originals, and a failed update would put back changed files."""

from pathlib import Path

from core.packages.carry import carry_installed_state

REWRITTEN = ["user_vars.json", "wiring.json", "patches_orig/printer.cfg", "symlink_orig/a.cfg"]
SHIPPED = "files/worker.py"


def _installed_folder(plugin_dir: Path) -> None:
    for relative_path in [*REWRITTEN, SHIPPED]:
        (plugin_dir / relative_path).parent.mkdir(parents=True, exist_ok=True)
        (plugin_dir / relative_path).write_text(f"installed {relative_path}\n")
    (plugin_dir / "user_vars.json").chmod(0o600)


def test_files_the_daemon_rewrites_are_copied_and_the_rest_hard_linked(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "installed"
    staged_dir = tmp_path / "staged"
    _installed_folder(plugin_dir)
    staged_dir.mkdir()

    carry_installed_state(plugin_dir, staged_dir, set(), frozenset())

    for relative_path in REWRITTEN:
        installed, carried = plugin_dir / relative_path, staged_dir / relative_path
        assert carried.read_text() == installed.read_text()
        assert carried.stat().st_ino != installed.stat().st_ino
    assert (staged_dir / "user_vars.json").stat().st_mode & 0o777 == 0o600
    assert (staged_dir / SHIPPED).stat().st_ino == (plugin_dir / SHIPPED).stat().st_ino


def test_rewriting_the_carried_settings_leaves_the_installed_ones_as_they_were(
    tmp_path: Path,
) -> None:
    plugin_dir = tmp_path / "installed"
    staged_dir = tmp_path / "staged"
    _installed_folder(plugin_dir)
    staged_dir.mkdir()
    carry_installed_state(plugin_dir, staged_dir, set(), frozenset())

    with (staged_dir / "user_vars.json").open("w") as rewritten:
        rewritten.write('{"WORKER_PORT": "1"}\n')

    assert (plugin_dir / "user_vars.json").read_text() == "installed user_vars.json\n"
