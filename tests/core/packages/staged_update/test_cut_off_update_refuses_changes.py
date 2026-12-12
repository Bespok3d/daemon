# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin whose update a cut stopped part way is left alone until the daemon starts again.

The startup put-right brings the replaced version back. Before, an uninstall or a new setting made
in the meantime looked done, and the next start undid it: the removed plugin came back, or the
saved setting was lost.
"""

import json
from pathlib import Path

import pytest

from core import packages
from tests.core.packages.fake_service_plugin import (
    Printer,
    install_version,
    installed_version,
    worker_manifest,
)
from tests.core.packages.staged_update.update_faults import (
    slot_names,
    update_cut_off_after_the_swap,
)

_HALF_DONE_UPDATE = ["replaced/spool-worker"]


def _saved_settings(printer: Printer) -> object:
    return json.loads((printer.plugin_dir / "user_vars.json").read_text())


def test_an_install_is_refused_while_an_earlier_update_is_not_put_right(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)

    with pytest.raises(ValueError, match="not finished"):
        install_version(printer, tmp_path, worker_manifest("0.3.0", ["a.cfg"]))

    assert installed_version(printer) == "0.2.0"
    assert slot_names(printer) == _HALF_DONE_UPDATE


def test_an_uninstall_is_refused_while_an_earlier_update_is_not_put_right(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)

    with pytest.raises(ValueError, match="not finished"):
        packages.uninstall("spool-worker", printer.vars)

    assert installed_version(printer) == "0.2.0"
    assert slot_names(printer) == _HALF_DONE_UPDATE


def test_a_batch_uninstall_is_refused_while_an_earlier_update_is_not_put_right(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)

    with pytest.raises(ValueError, match="not finished"):
        packages.uninstall_batch(["spool-worker"], printer.vars)

    assert installed_version(printer) == "0.2.0"
    assert slot_names(printer) == _HALF_DONE_UPDATE


def test_new_settings_are_refused_while_an_earlier_update_is_not_put_right(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    update_cut_off_after_the_swap(printer, tmp_path, monkeypatch)
    settings_before = _saved_settings(printer)

    with pytest.raises(ValueError, match="not finished"):
        packages.reconfigure("spool-worker", printer.vars, {"WORKER_PORT": "1"})

    assert _saved_settings(printer) == settings_before
    assert slot_names(printer) == _HALF_DONE_UPDATE
