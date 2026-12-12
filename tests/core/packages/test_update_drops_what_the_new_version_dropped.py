# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An update takes off the printer what the installed version placed and the new one does not.

Before, an update only placed what the new version listed: a link, a startup script or an autostart
link the new version dropped stayed behind, pointing at a file that was gone. Deactivate and
uninstall also went only by the manifest, so a link the jinni recorded and the manifest no longer
listed was never removed.
"""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages.switched_off_marker import DEACTIVATED_MARKER
from core.packages.wiring_record import WIRING_RECORD, forget_recorded_paths, recorded_links
from tests.core.packages.fake_service_plugin import (
    BOOT_SCRIPT,
    PLUGIN_ID,
    Printer,
    install_version,
    worker_manifest,
)

STOCK_CONFIG = "# the printer's own b.cfg\n"
AUTOSTART_LINK = "etc/init.d/autostart/s65worker"


def _recorded_paths(printer: Printer) -> set[str]:
    record = json.loads((printer.plugin_dir / WIRING_RECORD).read_text())
    return {step["path"] for step in record["reversions"]}


def _with_stock_config(printer: Printer) -> Path:
    stock = printer.link("b.cfg")
    stock.parent.mkdir(parents=True, exist_ok=True)
    stock.write_text(STOCK_CONFIG)
    return stock


def _record_stale_link(printer: Printer) -> Path:
    """A link an older version wired and the installed manifest no longer lists."""
    stale = printer.link("stale.cfg")
    stale.symlink_to(printer.plugin_dir / "files" / "worker.py")
    record_path = printer.plugin_dir / WIRING_RECORD
    record = json.loads(record_path.read_text())
    record["reversions"].append({"path": str(stale), "action": "unlink"})
    record_path.write_text(json.dumps(record))
    return stale


def test_an_update_unwires_a_dropped_link_and_puts_the_stock_file_back(
    printer: Printer, tmp_path: Path,
) -> None:
    stock = _with_stock_config(printer)
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg", "b.cfg"]))
    assert stock.is_symlink()

    install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    assert not stock.is_symlink()
    assert stock.read_text() == STOCK_CONFIG
    assert printer.link("a.cfg").is_symlink()
    assert str(stock) not in _recorded_paths(printer)

    packages.uninstall(PLUGIN_ID, printer.vars)

    assert not printer.link("a.cfg").exists()
    assert not printer.plugin_dir.exists()
    assert stock.read_text() == STOCK_CONFIG


def test_an_update_that_drops_the_service_stops_it_and_removes_its_startup_files(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    assert autostart.is_symlink()

    install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], service=False))

    assert f"{autostart} stop" in printer.jinni.ran
    assert not autostart.is_symlink()
    assert not (printer.plugin_dir / BOOT_SCRIPT).exists()


def test_an_update_whose_dropped_link_cannot_be_unwired_reports_it_and_switches_off(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg", "b.cfg"]))
    unwire_calls: list[list[str]] = []
    working_unwire = printer.jinni.unwire

    def unwire_down_once(plugin_dir: str, destinations: list[str]) -> list:
        unwire_calls.append(destinations)
        if len(unwire_calls) == 1:
            raise TimeoutError("the jinni did not answer")
        return working_unwire(plugin_dir, destinations)

    monkeypatch.setattr(printer.jinni, "unwire", unwire_down_once)
    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"]))

    assert [logged["ok"] for logged in log if logged["id"] == "retire"] == [False]
    assert (printer.plugin_dir / DEACTIVATED_MARKER).exists()


def test_deactivate_removes_a_link_only_the_wiring_record_names(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    stale = _record_stale_link(printer)

    packages.deactivate(PLUGIN_ID, printer.vars)

    assert not stale.is_symlink()


def test_uninstall_with_an_unreadable_manifest_removes_the_recorded_links(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    stale = _record_stale_link(printer)
    (printer.plugin_dir / "manifest.json").write_text("{ torn")

    packages.uninstall(PLUGIN_ID, printer.vars)

    assert not stale.is_symlink()
    assert not printer.link("a.cfg").is_symlink()


def test_recorded_links_are_the_unlink_steps_and_the_links_that_moved_a_stock_file_aside(
    tmp_path: Path,
) -> None:
    (tmp_path / WIRING_RECORD).write_text(json.dumps({"reversions": [
        {"path": "/cfg/linked.cfg", "action": "unlink"},
        {"path": "/cfg/over_stock.cfg", "action": "restore",
         "backup": str(tmp_path / "symlink_orig" / "__cfg__over_stock.cfg")},
        {"path": "/cfg/patched.cfg", "action": "restore",
         "backup": str(tmp_path / "patches_orig" / "__cfg__patched.cfg")},
    ]}))

    assert recorded_links(tmp_path) == {"/cfg/linked.cfg", "/cfg/over_stock.cfg"}

    forget_recorded_paths(tmp_path, {"/cfg/linked.cfg"})

    kept = json.loads((tmp_path / WIRING_RECORD).read_text())["reversions"]
    assert [step["path"] for step in kept] == ["/cfg/over_stock.cfg", "/cfg/patched.cfg"]
