# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Removing a plugin with its dependents is refused while any plugin in that chain has an update
a cut stopped part way, not only a direct dependent.

Before, only the direct dependents were checked. A dependent of a dependent was removed with the
rest, and the startup put-right then brought it back on its own. A dependent a cut left only in its
slots, with no installed folder, was not seen as a dependent at all.
"""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from core.packages import collecting_torn_plugins
from core.packages.batch_uninstaller import run_uninstall_batch
from core.packages.staged_update.cut_off_removal import refuse_removal_while_cut_off
from core.packages.staged_update.staging import staging_root
from core.packages.uninstaller import run_uninstall


def _installed_plugin(plugin_root: Path, plugin_id: str, provides: str, depends: str) -> None:
    _plugin_version(plugin_root / plugin_id, plugin_id, provides, depends)


def _plugin_version(plugin_dir: Path, plugin_id: str, provides: str, depends: str) -> None:
    plugin_dir.mkdir(parents=True)
    manifest = {
        "name": plugin_id,
        "version": "1.0.0",
        "provides": [provides] if provides else [],
        "depends": [depends] if depends else [],
        "install": {},
    }
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))


def _only_in_slots(plugin_root: Path, plugin_id: str, depends: str) -> None:
    """A cut between the put-back's two renames: both versions in slots, no installed folder."""
    for slot_kind in ("replaced", "rolled-back"):
        _plugin_version(staging_root(plugin_root) / slot_kind / plugin_id, plugin_id, "", depends)


def _cut_off_update_of(plugin_root: Path, plugin_id: str) -> None:
    replaced_version = staging_root(plugin_root) / "replaced" / plugin_id
    replaced_version.mkdir(parents=True)
    (replaced_version / "manifest.json").write_text("{}")


@pytest.fixture
def plugin_chain(tmp_path: Path) -> Path:
    """camera provides the stream, overlay needs it and provides a layer, recorder needs that."""
    plugin_root = tmp_path / "plugins"
    _installed_plugin(plugin_root, "camera", "stream", "")
    _installed_plugin(plugin_root, "overlay", "layer", "stream")
    _installed_plugin(plugin_root, "recorder", "", "layer")
    return plugin_root


@pytest.mark.parametrize("cut_off_plugin", ["overlay", "recorder"])
def test_removing_a_chain_is_refused_while_any_dependent_update_is_not_put_right(
    plugin_chain: Path, cut_off_plugin: str,
) -> None:
    _cut_off_update_of(plugin_chain, cut_off_plugin)

    with pytest.raises(ValueError, match="not finished"):
        run_uninstall(plugin_chain, "camera", {}, cascade=True)

    assert sorted(entry.name for entry in plugin_chain.iterdir()) == [
        "camera", "overlay", "recorder"]


@pytest.mark.parametrize("remove_camera", [
    lambda plugin_root: run_uninstall(plugin_root, "camera", {}, cascade=True),
    lambda plugin_root: run_uninstall_batch(plugin_root, ["camera"], {}, cascade=True),
], ids=["uninstall", "batch uninstall"])
def test_removing_what_a_dependent_left_only_in_its_slots_needs_is_refused(
    tmp_path: Path, remove_camera: Callable[[Path], object],
) -> None:
    plugin_root = tmp_path / "plugins"
    _installed_plugin(plugin_root, "camera", "stream", "")
    _only_in_slots(plugin_root, "overlay", "stream")

    with pytest.raises(ValueError, match="overlay is not finished"):
        remove_camera(plugin_root)

    assert (plugin_root / "camera" / "manifest.json").exists()


def test_an_unrelated_cut_off_update_is_not_reported_as_a_broken_plugin(tmp_path: Path) -> None:
    """Its rolled-back slot does not exist: that is no unreadable manifest to warn about."""
    plugin_root = tmp_path / "plugins"
    _installed_plugin(plugin_root, "camera", "stream", "")
    _installed_plugin(plugin_root, "fan", "", "")
    _plugin_version(staging_root(plugin_root) / "replaced" / "fan", "fan", "", "")

    with collecting_torn_plugins() as torn_plugins:
        refuse_removal_while_cut_off(plugin_root, ["camera"])

    assert torn_plugins == {}
