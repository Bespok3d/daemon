# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Faults that make an update fail or stop after the swap, so the put-back has something to undo."""

from pathlib import Path
from typing import Any

import pytest

from core.packages import installer
from core.packages.staged_update.staging import CUT_OFF_SLOTS, staging_root
from tests.core.packages.fake_service_plugin import Printer, install_version, worker_manifest


def update_cut_off_after_the_swap(
    printer: Printer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """0.1.0 installed, then 0.2.0 swapped in and applied, and the power goes before it settles."""
    install_version(printer, tmp_path, worker_manifest("0.1.0", ["a.cfg"]))
    with monkeypatch.context() as cut_off:
        cut_off.setattr(installer, "kept_or_undone", lambda *_args: ([], []))
        install_version(printer, tmp_path, worker_manifest("0.2.0", ["a.cfg", "b.cfg"],
                                                           service=False))


def slot_names(printer: Printer) -> list[str]:
    root = staging_root(printer.plugin_root)
    return sorted(f"{slot_kind}/{entry.name}" for slot_kind in CUT_OFF_SLOTS
                  if (root / slot_kind).is_dir() for entry in (root / slot_kind).iterdir())


def links_refused_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """The new version's links fail; the put-back's own re-apply of the old version then works."""
    working_create_symlinks = installer.create_symlinks
    calls: list[bool] = []

    def create_symlinks_refused_once(*args: Any) -> dict:
        calls.append(True)
        if len(calls) == 1:
            raise RuntimeError("the disk refused the link")
        return working_create_symlinks(*args)

    monkeypatch.setattr(installer, "create_symlinks", create_symlinks_refused_once)
