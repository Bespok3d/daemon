# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An error while an update is being settled still leaves the version the user had, working.

Before, an error while settling the install, dropping the replaced version, putting it back or
restarting it escaped the install, and the user was left with the new version switched off and
the old one set aside.
"""

from pathlib import Path

import pytest

from core import packages
from core.packages.staged_update import rollback, update_outcome
from core.results import item, phase
from tests.core.packages.fake_service_plugin import (
    PLUGIN_ID,
    Printer,
    install_version,
    installed_version,
    worker_manifest,
    worker_package,
)
from tests.core.packages.staged_update.update_faults import links_refused_once


def _raises(*_: object) -> None:
    raise OSError("the disk refused")


def _phase_oks(log: list[dict], phase_id: str) -> list[bool]:
    return [logged["ok"] for logged in log if logged["id"] == phase_id]


def _services_did_not_come_back(*_: object) -> list[dict]:
    return [phase("restart", "Restart services", [item("klipper is ready", ok=False)])]


def test_an_update_whose_settling_raises_puts_the_installed_version_back(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    monkeypatch.setattr(update_outcome, "finalize_install_outcome", _raises)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"]))

    assert _phase_oks(log, "finalize") == [False]
    assert _phase_oks(log, "rollback") == [True]
    assert installed_version(printer) == "0.1.0"
    assert not printer.link("b.cfg").exists()


def test_an_update_whose_replaced_version_cannot_be_dropped_puts_it_back(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    monkeypatch.setattr(update_outcome, "keep_new_version", _raises)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"]))

    assert _phase_oks(log, "rollback") == [True]
    assert installed_version(printer) == "0.1.0"


def test_a_put_back_that_raises_is_reported_not_raised(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    links_refused_once(monkeypatch)
    monkeypatch.setattr(rollback, "roll_back", _raises)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    assert _phase_oks(log, "rollback") == [False]


def test_a_put_back_version_whose_restart_raises_is_reported_not_raised(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    links_refused_once(monkeypatch)
    monkeypatch.setattr(update_outcome, "restart_phases", _raises)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    assert _phase_oks(log, "rollback") == [True]
    assert _phase_oks(log, "restart-installed") == [False]
    assert installed_version(printer) == "0.1.0"


def test_a_put_back_version_whose_services_do_not_come_back_is_reported_as_its_own_restart(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    links_refused_once(monkeypatch)
    monkeypatch.setattr(update_outcome, "restart_phases", _services_did_not_come_back)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    assert _phase_oks(log, "restart-installed") == [False]
    assert _phase_oks(log, "restart") == []


def test_a_batch_update_whose_replaced_version_cannot_be_dropped_puts_it_back(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    monkeypatch.setattr(update_outcome, "keep_new_version", _raises)
    build = tmp_path / "build-0.2.0"
    build.mkdir()
    package = worker_package(build, worker_manifest("0.2.0", ["a.cfg"]))

    rows = packages.update_batch(printer.vars, [package], {PLUGIN_ID: {"WORKER_PORT": "7912"}})

    plugin_row = next(row for row in rows if row["plugin_id"] == PLUGIN_ID)
    assert plugin_row["ok"] is False
    assert _phase_oks(plugin_row["log"], "rollback") == [True]
    assert installed_version(printer) == "0.1.0"
