# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A failed update leaves the version the user had, working, with its services running.

Before, any failure after the swap left the new version switched off and the old one gone, and a
swap that failed left the old version's stopped services down until the next boot.
"""

from pathlib import Path

import pytest

from core.packages.switched_off_marker import DEACTIVATED_MARKER
from tests.core.packages.fake_service_plugin import (
    AUTOSTART_LINK,
    Printer,
    install_version,
    installed_version,
    worker_manifest,
)
from tests.core.packages.staged_update.staging_probes import no_slot_left
from tests.core.packages.staged_update.update_faults import links_refused_once


def test_an_update_that_raises_after_the_swap_puts_the_installed_version_back(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    links_refused_once(monkeypatch)

    log = install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"]))

    assert [logged["ok"] for logged in log if logged["id"] == "apply"] == [False]
    assert [logged["ok"] for logged in log if logged["id"] == "rollback"] == [True]
    assert installed_version(printer) == "0.1.0"
    assert not (printer.plugin_dir / DEACTIVATED_MARKER).exists()
    assert printer.link("a.cfg").is_symlink()
    assert not printer.link("b.cfg").exists()
    assert no_slot_left(printer.plugin_root)


def test_a_put_back_version_has_its_service_started_again_at_once(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    links_refused_once(monkeypatch)

    install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg"], service=False))

    stop_at = printer.jinni.ran.index(f"{autostart} stop")
    assert f"{autostart} restart" in printer.jinni.ran[stop_at:]
    assert autostart.is_symlink()


def test_an_update_whose_install_no_printer_can_apply_is_refused_before_the_swap(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    unappliable = worker_manifest("0.2.0", ["a.cfg"])
    unappliable["install"]["kmodule"] = [{"name": "ghost", "module": "ghost.ko"}]

    with pytest.raises(ValueError, match="no place entry ships"):
        install_version(printer, tmp_path, unappliable)

    assert installed_version(printer) == "0.1.0"
    assert printer.link("a.cfg").is_symlink()
    assert no_slot_left(printer.plugin_root)
