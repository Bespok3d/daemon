# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which links the wiring record names, and what forgetting a path leaves in it."""

import json
from pathlib import Path

from core.packages.wiring_record import WIRING_RECORD, forget_recorded_paths, recorded_links


def _write_record(plugin_dir: Path) -> None:
    (plugin_dir / WIRING_RECORD).write_text(json.dumps({"reversions": [
        {"path": "/cfg/linked.cfg", "action": "unlink"},
        {"path": "/cfg/over_stock.cfg", "action": "restore",
         "backup": str(plugin_dir / "symlink_orig" / "__cfg__over_stock.cfg")},
        {"path": "/cfg/patched.cfg", "action": "restore",
         "backup": str(plugin_dir / "patches_orig" / "__cfg__patched.cfg")},
    ]}))


def test_recorded_links_are_the_unlink_steps_and_the_links_that_moved_a_stock_file_aside(
    tmp_path: Path,
) -> None:
    _write_record(tmp_path)

    assert recorded_links(tmp_path) == {"/cfg/linked.cfg", "/cfg/over_stock.cfg"}


def test_a_forgotten_path_leaves_the_other_steps_in_the_record(tmp_path: Path) -> None:
    _write_record(tmp_path)

    forget_recorded_paths(tmp_path, {"/cfg/linked.cfg"})

    kept = json.loads((tmp_path / WIRING_RECORD).read_text())["reversions"]
    assert [step["path"] for step in kept] == ["/cfg/over_stock.cfg", "/cfg/patched.cfg"]
