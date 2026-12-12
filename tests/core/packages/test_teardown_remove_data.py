# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Teardown with the user's choice to remove settings and data: the bespok3d config dir goes whole
at the end, and a jinni too old to remove it is refused before anything is taken off the printer."""
import json
from pathlib import Path

import pytest

from core import packages
from core.packages.errors import IncompatiblePairError
from tests.fakes import FakeKlipperJinni


def _printer_with_one_plugin_and_its_data(tmp_path: Path, device_jinni: FakeKlipperJinni) -> Path:
    plugin_dir = tmp_path / "usr" / "local" / "plugins" / "widget"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "manifest.json").write_text(
        json.dumps({"name": "widget", "install": {"symlinks": [], "patches": []}})
    )
    config_dir = tmp_path / "config" / "bespok3d"
    (config_dir / "klipper").mkdir(parents=True)
    (config_dir / "data").mkdir()
    (config_dir / "data" / "spools.json").write_text("{}")
    device_jinni.paths_override = {"BESPOK3D_KLIPPER": str(config_dir / "klipper")}
    return config_dir


def _jinni_reports(monkeypatch: pytest.MonkeyPatch, jinni_version: str) -> None:
    monkeypatch.setattr(
        "core.packages.pair_guard.jinni_client.capabilities_report",
        lambda: {"jinni_version": jinni_version},
    )


def test_teardown_keeps_settings_and_data_by_default(
    tmp_path: Path, device_jinni: FakeKlipperJinni,
) -> None:
    config_dir = _printer_with_one_plugin_and_its_data(tmp_path, device_jinni)

    packages.teardown({"BESPOK3D": str(tmp_path)})

    assert (config_dir / "data" / "spools.json").read_text() == "{}"


def test_teardown_removes_the_config_dir_when_the_user_asks(
    tmp_path: Path, device_jinni: FakeKlipperJinni,
) -> None:
    config_dir = _printer_with_one_plugin_and_its_data(tmp_path, device_jinni)

    packages.teardown({"BESPOK3D": str(tmp_path)}, remove_data=True)

    assert not config_dir.exists()
    assert not (tmp_path / "usr" / "local" / "plugins" / "widget").exists()


def test_a_jinni_too_old_to_remove_data_is_refused_before_anything_goes(
    tmp_path: Path, device_jinni: FakeKlipperJinni, monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_dir = _printer_with_one_plugin_and_its_data(tmp_path, device_jinni)
    _jinni_reports(monkeypatch, "0.2.0")

    with pytest.raises(IncompatiblePairError) as refused:
        packages.teardown({"BESPOK3D": str(tmp_path)}, remove_data=True)

    assert (refused.value.side, refused.value.required, refused.value.running) == (
        "jinni", "0.3.0", "0.2.0")
    assert (tmp_path / "usr" / "local" / "plugins" / "widget" / "manifest.json").exists()
    assert (config_dir / "data" / "spools.json").exists()


def test_a_development_build_of_the_first_capable_jinni_may_remove_data(
    tmp_path: Path, device_jinni: FakeKlipperJinni, monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_dir = _printer_with_one_plugin_and_its_data(tmp_path, device_jinni)
    _jinni_reports(monkeypatch, "0.3.0-pre")

    packages.teardown({"BESPOK3D": str(tmp_path)}, remove_data=True)

    assert not config_dir.exists()
