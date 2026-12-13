# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A plugin whose list of settings the printer cannot read, an entry with no name or a list that is
not a list, is refused in plain words before a file lands, never crashing the install; in a batch it
costs only itself. Already on the printer, a settings change is refused the same way, and recovery
switches it off and recovers the others."""

import json
from pathlib import Path

import pytest

from core import packages
from core.packages import required_settings, settings_shape, user_vars
from core.packages.deactivation import DEACTIVATED_MARKER, RECOVERY_FAILURE_MARKER
from core.packages.errors import PlacementError
from core.packages.recovery import run
from tests.package_fixtures import package_bytes

PLAIN_REFUSAL = "has a malformed list of settings, so the printer cannot use it"
BARE_INSTALL: dict[str, list[str]] = {"dirs": [], "symlinks": [], "patches": [], "start": []}

MALFORMED_SETTINGS = [
    {"requires": {"variables": [{"required": True}]}},
    {"requires": {"variables": [{"name": "  ", "required": True}]}},
    {"requires": {"variables": [{"name": 5}]}},
    {"requires": {"variables": ["SPOOLMAN_SERVER"]}},
    {"requires": {"variables": {"name": "SPOOLMAN_SERVER"}}},
    {"requires": {"variables": "SPOOLMAN_SERVER"}},
    {"requires": ["SPOOLMAN_SERVER"]},
    {"config": [{"type": "text", "required": True}]},
    {"config": [{"key": "", "type": "text"}]},
    {"config": ["SPOOLMAN_SERVER"]},
    {"config": {"key": "SPOOLMAN_SERVER"}},
    {"config": {}},
    {"config": False},
]

EMPTY_SETTINGS = [
    {},
    {"requires": None, "config": None},
    {"requires": {"variables": None}},
    {"requires": {}, "config": []},
]


def _manifest(name: str, settings: dict) -> dict:
    return {"name": name, "version": "0.1.0", "install": {}, **settings}


@pytest.mark.parametrize("settings", MALFORMED_SETTINGS)
def test_reading_malformed_settings_never_crashes(settings: dict) -> None:
    manifest = _manifest("spoolman", settings)

    assert user_vars.with_declared_defaults(manifest, {"KEPT": "yes"}) == {"KEPT": "yes"}
    assert required_settings.missing_required_vars(manifest, {}) == []


@pytest.mark.parametrize("settings", EMPTY_SETTINGS)
def test_a_left_out_or_null_settings_list_reads_as_empty(settings: dict) -> None:
    manifest = _manifest("spoolman", settings)

    assert settings_shape.malformed_settings_refusal("spoolman", manifest) is None
    assert settings_shape.named_variables(manifest) == []
    assert settings_shape.named_setting_fields(manifest) == []


@pytest.mark.parametrize("settings", MALFORMED_SETTINGS)
def test_install_refuses_malformed_settings_in_plain_words(
    settings: dict, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    package_path = tmp_path / "spoolman.b3"
    package_path.write_bytes(package_bytes(_manifest("spoolman", settings), {}))

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.install(package_path, {"BESPOK3D": str(tmp_path / "b3d")})

    assert not (plugin_root / "spoolman").exists()


@pytest.mark.parametrize("settings", MALFORMED_SETTINGS)
def test_a_batch_refuses_only_the_plugin_with_malformed_settings(
    settings: dict, tmp_path: Path, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    broken_path = tmp_path / "spoolman.b3"
    broken_path.write_bytes(package_bytes(_manifest("spoolman", settings), {}))
    good_path = tmp_path / "idle-timeout.b3"
    good_path.write_bytes(package_bytes(_manifest("idle-timeout", {}), {}))

    results = packages.install_batch({}, [broken_path, good_path], {})

    rows = {row["plugin_id"]: row for row in results}
    assert PLAIN_REFUSAL in rows["spoolman"]["reason"]
    assert rows["idle-timeout"]["ok"] is True
    assert not (plugin_root / "spoolman").exists()


def _installed(plugin_root: Path, plugin_id: str, settings: dict) -> None:
    plugin_dir = plugin_root / plugin_id
    plugin_dir.mkdir(parents=True)
    manifest = {"name": plugin_id, "version": "0.1.0", "install": BARE_INSTALL, **settings}
    (plugin_dir / "manifest.json").write_text(json.dumps(manifest))


@pytest.mark.parametrize("settings", MALFORMED_SETTINGS)
def test_a_settings_change_refuses_the_installed_malformed_plugin(
    settings: dict, plugin_root: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(packages, "PLUGIN_ROOT", plugin_root)
    _installed(plugin_root, "spoolman", settings)

    with pytest.raises(PlacementError, match=PLAIN_REFUSAL):
        packages.reconfigure("spoolman", {}, {})

    assert not (plugin_root / "spoolman" / user_vars.USER_VARS_FILE).exists()


@pytest.mark.parametrize("settings", MALFORMED_SETTINGS)
def test_recovery_switches_off_the_malformed_plugin_and_recovers_the_others(
    settings: dict, tmp_path: Path,
) -> None:
    plugin_root = tmp_path / "plugins"
    _installed(plugin_root, "spoolman", settings)
    _installed(plugin_root, "idle-timeout", {})

    results = run.run_recovery(tmp_path / "data", plugin_root, {})

    by_id = {result["plugin_id"]: result for result in results}
    assert by_id["spoolman"]["ok"] is False
    assert "malformed list of settings" in by_id["spoolman"]["reason"]
    assert (plugin_root / "spoolman" / DEACTIVATED_MARKER).exists()
    failure = json.loads((plugin_root / "spoolman" / RECOVERY_FAILURE_MARKER).read_text())
    assert failure == {"malformed_settings": True}
    assert by_id["idle-timeout"]["ok"] is True, by_id["idle-timeout"]["reason"]
