# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""In a batch too, a failed update leaves the version the user had, working.

Before, a plugin whose update failed in a batch, or that the batch's restart switched off, was left
with the new version switched off and the old one gone.
"""

from pathlib import Path

import pytest

from core import packages
from core.packages import batch
from core.packages.deactivation import deactivate_plugin
from core.packages.switched_off_marker import DEACTIVATED_MARKER
from core.results import SERVICES_PLUGIN_ID
from tests.core.packages.fake_service_plugin import (
    AUTOSTART_LINK,
    PLUGIN_ID,
    Printer,
    install_version,
    installed_version,
    worker_manifest,
    worker_package,
)
from tests.core.packages.staged_update.staging_probes import no_slot_left
from tests.core.packages.staged_update.update_faults import links_refused_once

SETTINGS = {PLUGIN_ID: {"WORKER_PORT": "7912"}}


def _plugin_row(rows: list[dict]) -> dict:
    return next(row for row in rows if row["plugin_id"] == PLUGIN_ID)


def _update_in_a_batch(printer: Printer, tmp_path: Path, manifest: dict) -> list[dict]:
    build = tmp_path / f"build-{manifest['version']}"
    build.mkdir()
    return packages.update_batch(printer.vars, [worker_package(build, manifest)], SETTINGS)


def test_a_batch_update_that_fails_puts_the_installed_version_back_and_restarts_it(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    links_refused_once(monkeypatch)

    rows = _update_in_a_batch(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], service=False))

    plugin_row = _plugin_row(rows)
    assert plugin_row["ok"] is False
    assert [logged["ok"] for logged in plugin_row["log"] if logged["id"] == "rollback"] == [True]
    assert installed_version(printer) == "0.1.0"
    assert not (printer.plugin_dir / DEACTIVATED_MARKER).exists()
    stop_at = printer.jinni.ran.index(f"{autostart} stop")
    assert f"{autostart} restart" in printer.jinni.ran[stop_at:]
    assert no_slot_left(printer.plugin_root)


def test_a_batch_update_the_restart_switched_off_gets_the_installed_version_back(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    restarted_with: list[list[str]] = []

    def restart_that_switches_off_the_new_version(
        _plugin_root: Path, restarts: list[str], vars: dict[str, str], _context: object,
    ) -> dict:
        restarted_with.append(restarts)
        services_row = {"plugin_id": SERVICES_PLUGIN_ID, "ok": True, "skipped": False,
                        "reason": "", "log": []}
        if len(restarted_with) > 1:
            return services_row
        deactivate_plugin(printer.plugin_dir, vars, "Klipper did not come back")
        return {**services_row, "auto_deactivated": PLUGIN_ID,
                "fix_detail": "Klipper did not come back"}

    monkeypatch.setattr(batch, "restart_services", restart_that_switches_off_the_new_version)

    rows = _update_in_a_batch(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"]))

    plugin_row = _plugin_row(rows)
    assert plugin_row["ok"] is False
    assert [logged["ok"] for logged in plugin_row["log"] if logged["id"] == "rollback"] == [True]
    assert installed_version(printer) == "0.1.0"
    assert not (printer.plugin_dir / DEACTIVATED_MARKER).exists()
    assert not printer.link("b.cfg").exists()
    assert len(restarted_with) == 2
    assert [row["plugin_id"] for row in rows].count(SERVICES_PLUGIN_ID) == 1
    assert no_slot_left(printer.plugin_root)


def test_a_batch_update_that_worked_drops_the_version_it_replaced(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))

    rows = _update_in_a_batch(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"]))

    assert _plugin_row(rows)["ok"] is True
    assert installed_version(printer) == "0.2.0"
    assert printer.link("b.cfg").is_symlink()
    assert no_slot_left(printer.plugin_root)
