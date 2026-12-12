# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A refused update leaves the installed version and its settings exactly as they were.

The new version is unpacked and checked beside the installed one, and takes its place only once
nothing refuses it. Before, it was unpacked over the installed version and its settings were saved
before the checks ran, so a refusal deleted the plugin the user had, and the settings with it.
"""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages.staged_update import staged_install
from tests.core.packages.fake_service_plugin import (
    PLUGIN_ID,
    Printer,
    install_version,
    worker_manifest,
    worker_package,
)

INSTALLED_SETTINGS = {"WORKER_PORT": "7912"}


def _settings(printer: Printer) -> dict[str, str]:
    return dict(json.loads((printer.plugin_dir / "user_vars.json").read_text()))


def _shipped(printer: Printer, name: str) -> str:
    return (printer.plugin_dir / "files" / name).read_text()


def _installed_version(printer: Printer) -> str:
    return str(json.loads((printer.plugin_dir / "manifest.json").read_text())["version"])


def test_an_update_refused_for_a_missing_setting_keeps_the_installed_version(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["worker.cfg"]))
    update = worker_package(tmp_path, worker_manifest("0.2.0", ["worker.cfg"]))

    with pytest.raises(packages.MissingSettingError):
        packages.install(update, printer.vars, {"WORKER_PORT": ""})

    assert _installed_version(printer) == "0.1.0"
    assert _settings(printer) == INSTALLED_SETTINGS
    assert _shipped(printer, "worker.cfg") == "# files/worker.cfg of 0.1.0\n"
    assert printer.link("worker.cfg").resolve() == (
        printer.plugin_dir / "files" / "worker.cfg").resolve()


def test_an_update_refused_inside_a_batch_keeps_the_installed_settings(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["worker.cfg"]))
    update = worker_package(tmp_path, worker_manifest("0.2.0", ["worker.cfg"]))

    results = packages.update_batch(printer.vars, [update], {PLUGIN_ID: {"WORKER_PORT": ""}})

    assert [result["ok"] for result in results if result["plugin_id"] == PLUGIN_ID] == [False]
    assert _installed_version(printer) == "0.1.0"
    assert _settings(printer) == INSTALLED_SETTINGS


def test_an_update_keeps_what_the_plugin_saved_and_drops_what_the_new_version_no_longer_ships(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["worker.cfg", "old.cfg"]))
    (printer.plugin_dir / "state.json").write_text('{"spools": 3}')

    install_version(printer, tmp_path, worker_manifest("0.2.0", ["worker.cfg"]))

    assert _installed_version(printer) == "0.2.0"
    assert _settings(printer) == INSTALLED_SETTINGS
    assert (printer.plugin_dir / "state.json").read_text() == '{"spools": 3}'
    assert not (printer.plugin_dir / "files" / "old.cfg").exists()
    assert _shipped(printer, "worker.cfg") == "# files/worker.cfg of 0.2.0\n"


def test_an_update_that_cannot_take_the_installed_place_fails_only_that_plugin_of_a_batch(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["worker.cfg"]))
    update = worker_package(tmp_path, worker_manifest("0.2.0", ["worker.cfg"]))

    def swap_refused(_staged_dir: Path, _plugin_dir: Path) -> None:
        raise ValueError("the new version could not take the installed one's place")

    monkeypatch.setattr(staged_install, "swap_in", swap_refused)
    results = packages.update_batch(printer.vars, [update], {PLUGIN_ID: INSTALLED_SETTINGS})

    assert [result["ok"] for result in results if result["plugin_id"] == PLUGIN_ID] == [False]
    assert _installed_version(printer) == "0.1.0"
    assert _settings(printer) == INSTALLED_SETTINGS


def test_a_plugin_named_like_the_staging_area_s_own_folders_updates_cleanly(
    printer: Printer, tmp_path: Path,
) -> None:
    for version in ("0.1.0", "0.2.0"):
        manifest = {**worker_manifest(version, ["worker.cfg"]), "name": "replaced"}
        packages.install(worker_package(tmp_path, manifest), printer.vars, INSTALLED_SETTINGS)

    updated = printer.plugin_root / "replaced"
    assert json.loads((updated / "manifest.json").read_text())["version"] == "0.2.0"
    assert not (updated / "replaced").exists()
