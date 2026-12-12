# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two plugins that each need the other's service are removed together by a cascade removal.

Before, the walk over dependents went round the loop until Python's recursion limit, so neither
plugin could be removed.
"""

import json
from pathlib import Path

import pytest

from core import packages


def _installed_plugin(plugin_root: Path, plugin_id: str, provides: str, depends: str) -> None:
    plugin_dir = plugin_root / plugin_id
    plugin_dir.mkdir(parents=True)
    manifest = {"name": plugin_id, "version": "0.1.0", "install": {},
                "provides": [provides], "depends": [depends]}
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))


@pytest.fixture
def plugins_needing_each_other(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", tmp_path)
    _installed_plugin(tmp_path, "camera", "stream", "layer")
    _installed_plugin(tmp_path, "overlay", "layer", "stream")
    return tmp_path


def test_a_cascade_removal_takes_both_plugins_that_need_each_other(
    plugins_needing_each_other: Path,
) -> None:
    removed = packages.uninstall("camera", {}, cascade=True)

    assert removed == ["overlay", "camera"]
    assert list(plugins_needing_each_other.iterdir()) == []


def test_a_batch_cascade_removal_takes_both_plugins_that_need_each_other(
    plugins_needing_each_other: Path,
) -> None:
    results = packages.uninstall_batch(["camera"], {}, cascade=True)

    assert [result["plugin_id"] for result in results] == ["camera"]
    assert list(plugins_needing_each_other.iterdir()) == []
