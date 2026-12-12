# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""An update a crash or a power cut stopped part way is put right when the daemon starts.

Before, such an update was only noticed at that plugin's next install, and until then the user had
the new version half applied and the old one gone.
"""

from pathlib import Path

import pytest

from core import packages
from core.packages.deactivation import deactivate_plugin
from core.packages.staged_update.staging import put_back_replaced
from core.packages.switched_off_marker import DEACTIVATED_MARKER
from tests.core.packages.fake_service_plugin import (
    AUTOSTART_LINK,
    Printer,
    install_version,
    installed_version,
    worker_manifest,
)
from tests.core.packages.staged_update.update_faults import (
    slot_names,
    update_cut_off_after_the_swap,
)


def test_an_update_cut_off_after_the_swap_is_put_back_at_start(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)
    assert slot_names(printer) == ["replaced/spool-worker"]
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    ran_before_start = len(printer.jinni.ran)

    put_right = packages.put_right_cut_off_updates(printer.vars)

    assert [logged["ok"] for logged in put_right if logged.get("id") == "rollback"] == [True]
    assert installed_version(printer) == "0.1.0"
    assert not (printer.plugin_dir / DEACTIVATED_MARKER).exists()
    assert printer.link("a.cfg").is_symlink()
    assert not printer.link("b.cfg").exists()
    assert f"{autostart} restart" in printer.jinni.ran[ran_before_start:]
    assert slot_names(printer) == []


def test_a_put_back_cut_off_part_way_is_finished_at_start(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)
    deactivate_plugin(printer.plugin_dir, printer.vars, "the update did not finish")
    put_back_replaced(printer.plugin_dir)
    assert slot_names(printer) == ["rolled-back/spool-worker"]
    autostart = Path(printer.vars["BESPOK3D"]) / AUTOSTART_LINK
    ran_before_start = len(printer.jinni.ran)

    packages.put_right_cut_off_updates(printer.vars)

    assert installed_version(printer) == "0.1.0"
    assert not (printer.plugin_dir / DEACTIVATED_MARKER).exists()
    assert printer.link("a.cfg").is_symlink()
    assert not printer.link("b.cfg").exists()
    assert f"{autostart} restart" in printer.jinni.ran[ran_before_start:]
    assert slot_names(printer) == []


def test_a_start_with_no_cut_off_update_changes_nothing(
    printer: Printer, tmp_path: Path,
) -> None:
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    ran_before_start = list(printer.jinni.ran)

    assert packages.put_right_cut_off_updates(printer.vars) == []
    assert printer.jinni.ran == ran_before_start

