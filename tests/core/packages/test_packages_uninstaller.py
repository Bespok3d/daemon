# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The uninstall family lives in core/packages/uninstaller.py: remove a plugin (and its installed
dependents, dependents-first) and run the core-service restart hooks the removal declares, so a
deleted [section] or web location actually leaves the running service."""

import json
import logging
from pathlib import Path

import pytest

from core.packages import uninstaller


def _install_manifest(plugin_root: Path, plugin_id: str, restart: list[str]) -> None:
    plugin_dir = plugin_root / plugin_id
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text(
        json.dumps({"name": plugin_id, "install": {"restart": restart}})
    )


def test_uninstaller_module_exposes_run_uninstall() -> None:
    assert callable(uninstaller.run_uninstall)


def test_removal_restart_commands_reads_manifests_and_dedupes_hooks(tmp_path: Path) -> None:
    _install_manifest(tmp_path, "alpha", ["klipper"])
    _install_manifest(tmp_path, "beta", ["klipper", "moonraker"])

    commands = uninstaller.removal_restart_commands(tmp_path, ["alpha", "beta"], {})

    assert commands == [
        "/etc/init.d/S60klipper restart",
        "/etc/init.d/S61moonraker restart",
    ]


def test_removal_restart_commands_skips_an_uninstalled_id(tmp_path: Path) -> None:
    _install_manifest(tmp_path, "alpha", ["moonraker"])

    commands = uninstaller.removal_restart_commands(tmp_path, ["alpha", "ghost"], {})

    assert commands == ["/etc/init.d/S61moonraker restart"]


def test_removing_a_plugin_that_is_already_gone_reports_nothing_removed(tmp_path: Path) -> None:
    # A removal that died partway, or a second click, must converge on the state the caller
    # asked for instead of failing on something nobody can act on.
    removed = uninstaller.run_uninstall(tmp_path, "ghost", {})

    assert removed == []


def test_teardown_logs_a_plugin_it_could_not_remove_and_removes_the_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    _install_manifest(tmp_path, "stuck-plugin", [])
    _install_manifest(tmp_path, "fine-plugin", [])
    removed: list[str] = []

    def _remove_or_fail(plugin_dir: Path, _vars: dict[str, str]) -> None:
        if plugin_dir.name == "stuck-plugin":
            raise OSError("device busy")
        removed.append(plugin_dir.name)

    monkeypatch.setattr(uninstaller, "_remove_one", _remove_or_fail)
    with caplog.at_level(logging.ERROR, logger=uninstaller.__name__):
        uninstaller.remove_all_plugins(tmp_path, {})
    assert removed == ["fine-plugin"]
    assert "could not remove plugin stuck-plugin" in caplog.text
    assert "device busy" in caplog.text
